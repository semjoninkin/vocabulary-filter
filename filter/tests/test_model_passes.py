# SPDX-License-Identifier: CC0-1.0
"""Tests for the model passes with a synthetic scorer. No model is loaded."""

from __future__ import annotations

import copy
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
FIXTURE = FILTER_DIR / "fixtures" / "models" / "models.yaml"
sys.path.insert(0, str(FILTER_DIR))
EMPTY_RULES = FILTER_DIR / "fixtures" / "empty" / "rules.yaml"
EMPTY_VERDICTS = FILTER_DIR / "fixtures" / "empty" / "verdicts.yaml"

import lexicon_filter  # noqa: E402
from lexer.models import load_models  # noqa: E402
from lexer.passes import model_entries, record_model_passes, review_order  # noqa: E402

LINES = [
    "neutral use",
    "emotional use",
    "toxic tool",
    "both resource and tool",
]


class SyntheticScorers:
    def __init__(self) -> None:
        self.created: list[str] = []
        self.calls: list[tuple[str, list[str]]] = []

    def __call__(self, entry: dict[str, Any]):
        key = entry["id"]
        self.created.append(key)

        def score(texts: Sequence[str]) -> list[list[dict[str, Any]]]:
            self.calls.append((key, list(texts)))
            result = []
            for text in texts:
                if entry["pass"] == "emotion":
                    positive = text.startswith(("emotional", "both"))
                    result.append(
                        [
                            {"label": "joy", "score": 0.5 if positive else 0.1},
                            {"label": "neutral", "score": 0.9},
                        ]
                    )
                else:
                    positive = text.startswith(("toxic", "both"))
                    result.append(
                        [{"label": "toxic", "score": 0.8 if positive else 0.49}]
                    )
            return result

        return score


def report_for(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / "notes.md").write_text(chr(10).join(LINES) + chr(10), encoding="utf-8")
    entries = lexicon_filter.load_words(REPO_ROOT / "words.yaml")
    return lexicon_filter.build_words_report(tmp_path, entries)


def test_selected_model_entries_run_in_registry_order() -> None:
    entries = load_models(FIXTURE)
    assert [entry["id"] for entry in model_entries(entries, "model")] == [
        "synthetic-emotion",
        "synthetic-toxicity",
    ]
    reversed_entries = list(reversed(entries))
    factory = SyntheticScorers()
    hit = {
        "file": "notes.md",
        "line": 1,
        "matched": "both use",
        "context": "text",
        "status": "needs_review",
    }
    record_model_passes([hit], model_entries(reversed_entries, "model"), factory)
    assert factory.created == ["synthetic-toxicity", "synthetic-emotion"]
    assert hit["model"] == {
        "passes": ["synthetic-toxicity", "synthetic-emotion"],
        "priority": 2,
    }


def test_union_and_priority_leave_statuses_unchanged(tmp_path: Path) -> None:
    report = report_for(tmp_path)
    before = copy.deepcopy(report)
    factory = SyntheticScorers()
    record_model_passes(report["hits"], model_entries(load_models(FIXTURE), "model"), factory)

    assert factory.created == ["synthetic-emotion", "synthetic-toxicity"]
    assert [key for key, _ in factory.calls] == factory.created
    assert factory.calls[0][1] == factory.calls[1][1]
    assert factory.calls[0][1].count(LINES[3]) == 1

    expected = {
        1: None,
        2: {"passes": ["synthetic-emotion"], "priority": 1},
        3: {"passes": ["synthetic-toxicity"], "priority": 1},
        4: {
            "passes": ["synthetic-emotion", "synthetic-toxicity"],
            "priority": 2,
        },
    }
    content = [hit for hit in report["hits"] if hit["context"] != "path"]
    assert {hit["line"] for hit in content} == {1, 2, 3, 4}
    for hit in content:
        if expected[hit["line"]] is None:
            assert "model" not in hit
        else:
            assert hit["model"] == expected[hit["line"]]

    stripped = copy.deepcopy(report)
    for hit in stripped["hits"]:
        hit.pop("model", None)
    assert stripped == before

    ordered = review_order(report["hits"])
    priorities = [hit.get("model", {}).get("priority", 0) for hit in ordered]
    assert priorities == sorted(priorities, reverse=True)
    assert priorities[0] == 2


def test_deferred_and_other_pass_references_are_skipped() -> None:
    entries = load_models(FIXTURE)
    entries[0]["status"] = "deferred"
    entries[1]["runs_in"] = "cleanup"
    factory = SyntheticScorers()
    hits = [{"matched": "both use", "status": "needs_review"}]
    record_model_passes(hits, model_entries(entries, "model"), factory)
    assert factory.created == []
    assert "model" not in hits[0]


def test_repository_registry_selects_emotion_then_toxicity() -> None:
    entries = model_entries(load_models(REPO_ROOT / "models.yaml"), "model")
    assert [entry["id"] for entry in entries] == ["emotion", "toxicity"]


def test_no_hits_load_no_model() -> None:
    factory = SyntheticScorers()
    record_model_passes([], model_entries(load_models(FIXTURE), "model"), factory)
    assert factory.created == []


def test_mismatched_scores_are_rejected() -> None:
    hits = [{"matched": "use", "status": "needs_review"}]
    with pytest.raises(ValueError, match="returned 0 results"):
        record_model_passes(hits, model_entries(load_models(FIXTURE), "model"), lambda entry: lambda texts: [])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("threshold", None),
        ("threshold", -0.1),
        ("threshold", 1.1),
        ("threshold", True),
        ("threshold", "0.5"),
        ("ignored_labels", None),
        ("ignored_labels", "neutral"),
        ("ignored_labels", [1]),
    ],
)
def test_invalid_decision_fields_are_rejected(
    tmp_path: Path, field: str, value: Any
) -> None:
    import yaml

    entries = load_models(FIXTURE)
    entries[0][field] = value
    path = tmp_path / "registry.yaml"
    path.write_text(yaml.safe_dump({"models": entries}), encoding="utf-8")
    with pytest.raises(ValueError, match=field):
        load_models(path)


def test_command_line_runs_model_passes_only_when_requested(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "notes.md").write_text("both use" + chr(10), encoding="utf-8")
    out = tmp_path / "report.json"
    common = ["--repo-root", str(root), "--out", str(out)]
    factory = SyntheticScorers()

    def forbidden(entry: dict[str, Any]):
        raise AssertionError("a model scorer was created")

    monkeypatch.setattr(lexicon_filter, "create_transformers_scorer", forbidden)
    assert lexicon_filter.main(common + ["--dry-run"]) == 0
    dry = json.loads(out.read_text(encoding="utf-8"))
    assert set(dry) == {"stage", "markdown_files", "tokens"}
    assert lexicon_filter.main(common + ["--match-words", "--rules", str(EMPTY_RULES), "--verdicts", str(EMPTY_VERDICTS)]) == 0
    plain = json.loads(out.read_text(encoding="utf-8"))
    assert all("model" not in hit for hit in plain["hits"])

    monkeypatch.setattr(lexicon_filter, "create_transformers_scorer", factory)
    assert lexicon_filter.main(common + ["--match-words", "--model-passes", "--rules", str(EMPTY_RULES), "--verdicts", str(EMPTY_VERDICTS)]) == 0
    assert factory.created == ["emotion", "toxicity"]
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["hits"][0]["model"] == {
        "passes": ["emotion", "toxicity"],
        "priority": 2,
    }
    assert report["hits"][0]["status"] == plain["hits"][0]["status"]


def test_model_passes_require_word_matching() -> None:
    with pytest.raises(SystemExit) as error:
        lexicon_filter.parse_args(["--dry-run", "--model-passes"])
    assert error.value.code == 2
