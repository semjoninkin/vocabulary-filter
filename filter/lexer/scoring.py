# SPDX-License-Identifier: CC0-1.0
"""Stage 2 dictionary scoring: lookups and summaries by word group.

Input: words.yaml entries, filter hits, gold items, and parsed lexicons.
Output: per-entry and per-hit lexicon scores and group summaries with counts,
coverage, mean and median NRC VAD, shares of General Inquirer categories, and
Moral Foundations counts. Scores are descriptive statistics only.
Depends on matching, lemmatization, tokenization, report, and lexicons.
"""

from __future__ import annotations

import statistics
from collections import Counter
from typing import Any

from .lemmatization import lemmatize_tokens
from .lexicons import Lexicon
from .matching import WordEntry, match_text, single_word_key
from .report import build_words_report
from .tokenization import WORD_PATTERN, normalize_apostrophes

GI_MAIN_CATEGORIES = (
    "Positiv",
    "Negativ",
    "Strong",
    "Weak",
    "Active",
    "Passive",
    "Power",
    "Submit",
    "Hostile",
    "Means",
)
VAD_DIMENSIONS = ("valence", "arousal", "dominance")


def lemma_of(word: str) -> str:
    """Return the spaCy lemma of a single word, lemmatized in isolation."""
    normalized = normalize_apostrophes(word)
    spans = [match.span() for match in WORD_PATTERN.finditer(normalized)]
    if len(spans) != 1:
        return normalized.lower()
    return lemmatize_tokens(normalized, spans)[0]


def lemmas_in_text(text: str, pieces: list[str]) -> dict[str, str]:
    """Lemmatize matched pieces in the context of the text that contains them."""
    normalized = normalize_apostrophes(text)
    spans = [match.span() for match in WORD_PATTERN.finditer(normalized)]
    lemmas = lemmatize_tokens(normalized, spans) if spans else []
    tokens = [normalized[start:end].lower() for start, end in spans]
    result: dict[str, str] = {}
    for piece in pieces:
        key = normalize_apostrophes(piece).lower().strip()
        if key in result:
            continue
        words = [m.group(0).lower() for m in WORD_PATTERN.finditer(key)]
        if len(words) != 1:
            result[key] = key
            continue
        found = key
        for index in range(len(tokens) - len(words) + 1):
            if tokens[index] == words[0]:
                found = lemmas[index]
                break
        result[key] = found
    return result


def score_keys(keys: list[str], lexicons: dict[str, Lexicon]) -> dict[str, Any]:
    """Look up the first matching key in each lexicon."""
    scores: dict[str, Any] = {}
    gi = lexicons.get("general-inquirer")
    if gi is not None:
        hit = next(((key, gi.lookup(key)) for key in keys if gi.lookup(key) is not None), None)
        scores["general_inquirer"] = (
            {"found": True, "lookup": hit[0], "categories": sorted(hit[1])}
            if hit
            else {"found": False}
        )
    vad = lexicons.get("nrc-vad")
    if vad is not None:
        hit = next(((key, vad.lookup(key)) for key in keys if vad.lookup(key) is not None), None)
        scores["nrc_vad"] = (
            {"found": True, "lookup": hit[0], **hit[1]} if hit else {"found": False}
        )
    mfd = lexicons.get("mfd")
    if mfd is not None:
        hit = next(((key, mfd.lookup(key)) for key in keys if mfd.lookup(key) is not None), None)
        scores["mfd"] = (
            {"found": True, "lookup": hit[0], "tags": hit[1]} if hit else {"found": False}
        )
    return scores


LEXICON_KEYS = {
    "general-inquirer": "general_inquirer",
    "nrc-vad": "nrc_vad",
    "mfd": "mfd",
}


def score_entries(entries: list[WordEntry], lexicons: dict[str, Lexicon]) -> list[dict[str, Any]]:
    """Score every words.yaml entry by its word and its lemma."""
    scored: list[dict[str, Any]] = []
    for entry in entries:
        record: dict[str, Any] = {
            "word": entry.word,
            "category": entry.category,
            "status": entry.status,
            "mode": entry.mode,
        }
        key = single_word_key(entry.word) if entry.mode == "word" else None
        if key is None:
            record["lookup"] = "not_applicable"
            record["scores"] = {}
        else:
            lemma = lemma_of(key)
            keys = [key] + ([lemma] if lemma != key else [])
            record["lookup"] = keys
            record["scores"] = score_keys(keys, lexicons)
        scored.append(record)
    return scored


def rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def vad_stats(scores: list[dict[str, Any]]) -> dict[str, Any]:
    found = [s["nrc_vad"] for s in scores if s.get("nrc_vad", {}).get("found")]
    stats: dict[str, Any] = {"found": len(found)}
    for dimension in VAD_DIMENSIONS:
        values = [item[dimension] for item in found]
        stats[dimension] = {
            "mean": rounded(statistics.fmean(values)) if values else None,
            "median": rounded(statistics.median(values)) if values else None,
        }
    return stats


def gi_stats(scores: list[dict[str, Any]], top: int = 8) -> dict[str, Any]:
    found = [s["general_inquirer"] for s in scores if s.get("general_inquirer", {}).get("found")]
    counts = Counter(category for item in found for category in item["categories"])
    share = {
        name: {"count": counts.get(name, 0), "share": rounded(counts.get(name, 0) / len(found)) if found else None}
        for name in GI_MAIN_CATEGORIES
    }
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:top]
    return {
        "found": len(found),
        "main_categories": share,
        "top_categories": [
            {"category": name, "count": count, "share": rounded(count / len(found))}
            for name, count in ranked
        ],
        "all_categories": dict(sorted(counts.items())),
    }


def mfd_stats(scores: list[dict[str, Any]]) -> dict[str, Any]:
    found = [s["mfd"] for s in scores if s.get("mfd", {}).get("found")]
    foundations = Counter(tag["foundation"] for item in found for tag in item["tags"])
    polarities = Counter(
        f"{tag['foundation']}.{tag['polarity']}" if tag["polarity"] else tag["foundation"]
        for item in found
        for tag in item["tags"]
    )
    return {
        "found": len(found),
        "foundations": dict(sorted(foundations.items())),
        "foundation_polarity": dict(sorted(polarities.items())),
    }


def summarize_group(records: list[dict[str, Any]], lexicons: dict[str, Lexicon]) -> dict[str, Any]:
    """Summarize scored records (entries or hits) for one group."""
    applicable = [r for r in records if r.get("lookup") != "not_applicable"]
    scores = [r["scores"] for r in applicable]
    summary: dict[str, Any] = {
        "n": len(records),
        "applicable": len(applicable),
        "not_applicable": len(records) - len(applicable),
    }
    coverage: dict[str, Any] = {}
    for lexicon_id in lexicons:
        key = LEXICON_KEYS.get(lexicon_id, lexicon_id)
        found = sum(1 for s in scores if s.get(key, {}).get("found"))
        coverage[lexicon_id] = {
            "found": found,
            "of_applicable": len(applicable),
            "share": rounded(found / len(applicable)) if applicable else None,
        }
    summary["coverage"] = coverage
    if "nrc-vad" in lexicons:
        summary["nrc_vad"] = vad_stats(scores)
    if "general-inquirer" in lexicons:
        summary["general_inquirer"] = gi_stats(scores)
    if "mfd" in lexicons:
        summary["mfd"] = mfd_stats(scores)
    return summary


def group_by_category(
    records: list[dict[str, Any]], lexicons: dict[str, Lexicon], active_only: bool
) -> dict[str, Any]:
    selected = [r for r in records if not active_only or r.get("status") != "cleared"]
    groups: dict[str, list[dict[str, Any]]] = {}
    for record in selected:
        groups.setdefault(record["category"], []).append(record)
    return {
        "overall": summarize_group(selected, lexicons),
        "by_category": {
            category: summarize_group(groups[category], lexicons) for category in sorted(groups)
        },
    }


def score_hits(
    hits: list[dict[str, Any]],
    texts: dict[str, str],
    lexicons: dict[str, Lexicon],
) -> list[dict[str, Any]]:
    """Score hits by the lemma of their matched text."""
    by_file: dict[str, list[str]] = {}
    for hit in hits:
        by_file.setdefault(hit["file"], []).append(hit["matched"])
    lemma_maps = {
        file: lemmas_in_text(texts.get(file, ""), pieces) for file, pieces in by_file.items()
    }
    scored: list[dict[str, Any]] = []
    for hit in hits:
        matched = normalize_apostrophes(hit["matched"]).lower().strip()
        lemma = lemma_maps[hit["file"]].get(matched, matched)
        words = [m.group(0).lower() for m in WORD_PATTERN.finditer(matched)]
        record = {
            "file": hit["file"],
            "line": hit.get("line"),
            "term": hit["term"],
            "category": hit["category"],
            "matched": hit["matched"],
            "match_type": hit.get("match_type"),
            "status": hit.get("status"),
        }
        if len(words) != 1:
            record["lookup"] = "not_applicable"
            record["scores"] = {}
        else:
            keys = [lemma] + ([words[0]] if words[0] != lemma else [])
            record["lookup"] = keys
            record["scores"] = score_keys(keys, lexicons)
        scored.append(record)
    return scored


def repository_hits(root: Any, entries: list[WordEntry]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Return the default repository self-scan hits and the scanned texts."""
    from pathlib import Path

    from .report import find_scan_files

    report = build_words_report(Path(root), entries)
    texts: dict[str, str] = {}
    for path in find_scan_files(Path(root)):
        texts[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8")
    return report["hits"], texts


def gold_hits(
    items: list[dict[str, Any]], entries: list[WordEntry], lexicons: dict[str, Lexicon]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Score gold-corpus hits for each item's tested term, grouped by label."""
    scored: list[dict[str, Any]] = []
    for item in items:
        hits = [
            hit
            for hit in match_text(item["text"], entries, item["id"])
            if hit["term"] == item["term"]
        ]
        texts = {item["id"]: item["text"]}
        for record in score_hits(hits, texts, lexicons):
            record["gold_id"] = item["id"]
            record["label"] = item["label"]
            scored.append(record)
    labels = sorted({item["label"] for item in items})
    summary = {
        "items": len(items),
        "items_by_label": dict(Counter(item["label"] for item in items)),
        "hits": len(scored),
        "by_label": {
            label: summarize_group([r for r in scored if r["label"] == label], lexicons)
            for label in labels
        },
    }
    # Also score each item's tested term once, independent of whether it was hit.
    terms: list[dict[str, Any]] = []
    for item in items:
        key = single_word_key(item["term"])
        record = {"category": item["label"], "label": item["label"], "term": item["term"]}
        if key is None:
            record["lookup"] = "not_applicable"
            record["scores"] = {}
        else:
            lemma = lemma_of(key)
            keys = [key] + ([lemma] if lemma != key else [])
            record["lookup"] = keys
            record["scores"] = score_keys(keys, lexicons)
        terms.append(record)
    summary["target_terms_by_label"] = {
        label: summarize_group([r for r in terms if r["label"] == label], lexicons)
        for label in labels
    }
    return scored, summary


def fmt(value: Any) -> str:
    if value is None:
        return "–"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def markdown_summary(summary: dict[str, Any]) -> str:
    """Render the stage 2 summary as Markdown tables."""
    lines = ["## Stage 2 dictionary scores", ""]
    lines.append("| Lexicon | Version | Status | SHA-256 |")
    lines.append("|---|---|---|---|")
    for lex in summary["lexicons"]:
        lines.append(
            f"| {lex['name']} | {lex['version']} | {lex['status']} | {lex.get('sha256') or '–'} |"
        )
    lines.append("")
    lexicon_ids = [lex["id"] for lex in summary["lexicons"] if lex["status"] == "ok"]

    def coverage_cells(group: dict[str, Any]) -> list[str]:
        cells = []
        for lexicon_id in lexicon_ids:
            cov = group["coverage"].get(lexicon_id)
            cells.append(f"{cov['found']}/{cov['of_applicable']}" if cov else "–")
        return cells

    def vad_cells(group: dict[str, Any]) -> list[str]:
        vad = group.get("nrc_vad")
        if not vad:
            return ["–", "–", "–"]
        return [fmt(vad[d]["mean"]) for d in VAD_DIMENSIONS]

    def top_gi(group: dict[str, Any]) -> str:
        gi = group.get("general_inquirer")
        if not gi or not gi["top_categories"]:
            return "–"
        return ", ".join(f"{c['category']} {c['count']}" for c in gi["top_categories"][:5])

    def mfd_cell(group: dict[str, Any]) -> str:
        mfd = group.get("mfd")
        if not mfd or not mfd["foundations"]:
            return "–"
        return ", ".join(f"{k} {v}" for k, v in sorted(mfd["foundations"].items(), key=lambda kv: (-kv[1], kv[0])))

    header = ["Group", "n", "applicable"] + [f"found {i}" for i in lexicon_ids] + [
        "mean V", "mean A", "mean D", "top GI categories", "MFD foundations"
    ]
    for title, section in (
        ("words.yaml entries by category (active entries)", summary["entries"]),
        ("Repository self-scan hits by category", summary["repository_hits"]),
    ):
        lines.append(f"### {title}")
        lines.append("")
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "---|" * len(header))
        rows = [("overall", section["overall"])] + list(section["by_category"].items())
        for name, group in rows:
            cells = [name, str(group["n"]), str(group["applicable"])] + coverage_cells(group)
            cells += vad_cells(group) + [top_gi(group), mfd_cell(group)]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")

    gold = summary["gold"]
    lines.append("### Gold corpus by label")
    lines.append("")
    lines.append(
        "| Label | items | hits | hits with VAD | mean V | mean A | mean D | tested terms with VAD | term mean V | term mean A | term mean D |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for label, group in gold["by_label"].items():
        terms = gold["target_terms_by_label"].get(label, {})
        vad = group.get("nrc_vad", {})
        tvad = terms.get("nrc_vad", {})
        cells = [
            label,
            str(gold["items_by_label"].get(label, 0)),
            str(group["n"]),
            str(vad.get("found", "–")),
        ] + vad_cells(group) + [str(tvad.get("found", "–"))]
        cells += [fmt(tvad[d]["mean"]) if tvad else "–" for d in VAD_DIMENSIONS]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append(
        "Scores are descriptive statistics from external dictionaries. They do not "
        "decide whether a word is problematic, and they never fail CI."
    )
    lines.append("")
    return "\n".join(lines)
