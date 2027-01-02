# SPDX-License-Identifier: CC0-1.0
"""Evaluation of the filter against the labeled gold corpus.

Input: gold items and compiled words.yaml entries.
Output: per-item outcomes and precision, recall, and F1 for two views.
Depends on matching.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .matching import WordEntry, match_text

LABELS = ("problematic", "technical", "absent", "unclear")
NEGATIVE_LABELS = ("technical", "absent")
VIEWS = ("all_hits", "flagged_only")
MATCH_TYPES = ("exact", "lemma", "stem")


def ratio(numerator: int, denominator: int) -> float | None:
    """Return numerator / denominator, or None when the denominator is zero."""
    if denominator == 0:
        return None
    return numerator / denominator


def metrics(tp: int, fp: int, fn: int, tn: int) -> dict[str, Any]:
    """Return counts and precision, recall, and F1."""
    precision = ratio(tp, tp + fp)
    recall = ratio(tp, tp + fn)
    if precision is None or recall is None or precision + recall == 0:
        f1 = None
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def asserted_hits(hits: list[dict[str, Any]], term: str, view: str) -> list[dict[str, Any]]:
    """Return hits for one term that count as asserted in the given view."""
    selected = [hit for hit in hits if hit.get("term", term) == term]
    if view == "flagged_only":
        selected = [hit for hit in selected if hit["status"] == "flagged"]
    return selected


def evaluate_item(item: dict[str, Any], entries: list[WordEntry]) -> dict[str, Any]:
    """Match one gold sentence and record the hits for its tested term."""
    hits = match_text(item["text"], entries, item["id"])
    term_hits = [hit for hit in hits if hit["term"] == item["term"]]
    return {
        "id": item["id"],
        "term": item["term"],
        "label": item["label"],
        "text": item["text"],
        "note": item.get("note"),
        "hits": [
            {
                "matched": hit["matched"],
                "match_type": hit["match_type"],
                "status": hit["status"],
                "context": hit["context"],
            }
            for hit in term_hits
        ],
    }


def outcome(label: str, asserted: bool) -> str | None:
    """Classify one evaluated item. Unclear items have no outcome."""
    if label == "unclear":
        return None
    if label == "problematic":
        return "tp" if asserted else "fn"
    if label in NEGATIVE_LABELS:
        return "fp" if asserted else "tn"
    raise ValueError(f"Unknown label {label!r}")


def summarize(results: list[dict[str, Any]], view: str) -> dict[str, Any]:
    """Compute overall and per-term metrics for one view."""
    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    by_term: dict[str, dict[str, int]] = defaultdict(
        lambda: {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    )
    by_type = {
        match_type: {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
        for match_type in MATCH_TYPES
    }
    unclear = 0
    for result in results:
        if result["label"] == "unclear":
            unclear += 1
            continue
        selected = asserted_hits(result["hits"], result["term"], view)
        kind = outcome(result["label"], bool(selected))
        assert kind is not None
        counts[kind] += 1
        by_term[result["term"]][kind] += 1
        types = {hit["match_type"] for hit in selected}
        for match_type in MATCH_TYPES:
            if match_type in types:
                if kind in ("tp", "fp"):
                    by_type[match_type][kind] += 1
            elif kind in ("fn", "tn"):
                by_type[match_type][kind] += 1
    return {
        "overall": metrics(**counts),
        "unclear_excluded": unclear,
        "by_term": {
            term: metrics(**by_term[term])
            for term in sorted(by_term)
        },
        "by_match_type": {
            match_type: metrics(**by_type[match_type])
            for match_type in MATCH_TYPES
        },
    }


def evaluate(items: list[dict[str, Any]], entries: list[WordEntry]) -> dict[str, Any]:
    """Evaluate every gold item and return the report dictionary."""
    results = [evaluate_item(item, entries) for item in items]
    labels = {label: sum(1 for item in items if item["label"] == label) for label in LABELS}
    return {
        "corpus_size": len(items),
        "counts_by_label": labels,
        "items": results,
        "views": {view: summarize(results, view) for view in VIEWS},
    }


def format_metric(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.3f}"


def markdown_summary(report: dict[str, Any]) -> str:
    """Return a Markdown summary of the evaluation."""
    lines = [
        "# Gold corpus evaluation",
        "",
        "Report-only. Metric values do not fail CI.",
        "",
        f"Items: {report['corpus_size']}. "
        + ", ".join(
            f"{label}: {report['counts_by_label'][label]}" for label in LABELS
        )
        + ".",
        "",
        "| View | TP | FP | FN | TN | Precision | Recall | F1 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for view in VIEWS:
        overall = report["views"][view]["overall"]
        lines.append(
            f"| {view} | {overall['tp']} | {overall['fp']} | {overall['fn']} | "
            f"{overall['tn']} | {format_metric(overall['precision'])} | "
            f"{format_metric(overall['recall'])} | {format_metric(overall['f1'])} |"
        )
    lines.extend(["", "## By match type", ""])
    lines.append("| View | Match type | TP | FP | FN | TN | Precision | Recall | F1 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for view in VIEWS:
        for match_type in MATCH_TYPES:
            row = report["views"][view]["by_match_type"][match_type]
            lines.append(
                f"| {view} | {match_type} | {row['tp']} | {row['fp']} | {row['fn']} | "
                f"{row['tn']} | {format_metric(row['precision'])} | "
                f"{format_metric(row['recall'])} | {format_metric(row['f1'])} |"
            )
    lines.extend(["", "## By term, all hits", ""])
    lines.append("| Term | TP | FP | FN | TN | Precision | Recall | F1 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for term, row in report["views"]["all_hits"]["by_term"].items():
        lines.append(
            f"| {term} | {row['tp']} | {row['fp']} | {row['fn']} | {row['tn']} | "
            f"{format_metric(row['precision'])} | {format_metric(row['recall'])} | "
            f"{format_metric(row['f1'])} |"
        )
    lines.append("")
    return "\n".join(lines)
