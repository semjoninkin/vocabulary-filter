# SPDX-License-Identifier: CC0-1.0
"""Stage 1 tests for deterministic matching against the local word list."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
FIXTURES = FILTER_DIR / "fixtures"
sys.path.insert(0, str(FILTER_DIR))

import lexicon_filter  # noqa: E402


def assert_fixture_category(category: str) -> None:
    """Assert that every fixture in a category produces exactly the expected hits."""
    expected: dict[str, Any] = json.loads(
        (FIXTURES / "expected.json").read_text(encoding="utf-8")
    )
    assert set(expected) == {
        "positive",
        "negative",
        "false_positive",
        "markdown",
        "line_breaks",
        "apostrophes",
        "word_forms",
        "stem",
        "precedence",
        "reviews",
    }
    entries = lexicon_filter.load_words(REPO_ROOT / "words.yaml")
    report = lexicon_filter.build_words_report(FIXTURES / category, entries)

    wanted: list[dict[str, Any]] = []
    for relative in sorted(expected[category]):
        wanted.extend(expected[category][relative])

    assert list(report["files"]) == sorted(expected[category])
    actual = [
        {**hit, "file": f"{category}/{hit['file']}"}
        for hit in report["hits"]
        if hit["context"] != "path"
    ]
    assert actual == wanted
    assert report["hit_count"] == len(wanted) + report["counts_by_context"]["path"]
    assert sum(1 for hit in report["hits"] if hit["context"] == "path") == report["counts_by_context"]["path"]

    if category == "negative":
        assert actual == []
    elif category == "positive":
        assert actual
        # Temporary routing sends every hit to manual review.
        assert all(hit["status"] == "needs_review" for hit in actual)
    elif category == "false_positive":
        assert actual
        assert all(hit["status"] == "needs_review" for hit in actual)
    assert report["notes"] == [lexicon_filter.REVIEW_NOTE, lexicon_filter.WORD_FORMS_NOTE]


def test_positive() -> None:
    """Texts containing vocabulary from words.yaml produce the expected hits."""
    assert_fixture_category("positive")


def test_negative() -> None:
    """Clean technical and mathematical texts produce no hits."""
    assert_fixture_category("negative")


def test_false_positive() -> None:
    """Mathematical and technical senses are marked for manual review."""
    assert_fixture_category("false_positive")


def test_repository_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The default repository scan has the expected structure and excludes filter/."""
    entries = lexicon_filter.load_words(REPO_ROOT / "words.yaml")
    output = Path(os.environ.get("FILTER_TEST_REPORT", str(tmp_path / "report.json")))
    monkeypatch.chdir(REPO_ROOT)
    result = lexicon_filter.main(
        ["--repo-root", str(REPO_ROOT), "--out", str(output), "--match-words"]
    )
    assert result == 0
    report = json.loads(output.read_text(encoding="utf-8"))

    # "rejected" is present only when the verification pass rejected hits.
    assert set(report) - {"rejected"} == {
        "stage",
        "mode",
        "markdown_files",
        "python_files",
        "include_code",
        "files",
        "hit_count",
        "pipeline",
        "counts_by_status",
        "counts_by_match_type",
        "counts_by_context",
        "notes",
        "hits",
    }
    assert report["stage"] == 1
    assert report["mode"] == "words"
    assert report["pipeline"] == [
        "tokenization",
        "stemming",
        "spacy_lemmatization",
        "matching",
        "report",
    ]
    assert isinstance(report["files"], dict)
    assert {"README.md", "SOURCES.md"} <= set(report["files"])
    assert report["markdown_files"] == len(report["files"])
    assert all(
        isinstance(count, int) and count >= 0 for count in report["files"].values()
    )
    assert not any(
        name == "filter" or name.startswith("filter/") or ".git" in Path(name).parts
        for name in report["files"]
    )
    content_hits = [hit for hit in report["hits"] if hit["context"] != "path"]
    path_hits = [hit for hit in report["hits"] if hit["context"] == "path"]
    assert report["hits"] == content_hits + path_hits
    assert content_hits == sorted(
        content_hits, key=lambda hit: (hit["file"], hit["line"])
    )
    assert path_hits == sorted(path_hits, key=lambda hit: hit["file"])
    for hit in report["hits"]:
        fields = {
            "file",
            "line",
            "term",
            "category",
            "matched",
            "status",
            "keep",
            "context",
            "match_type",
            "decision",
            "review_note",
            "file_type",
        }
        if hit["context"] == "path":
            fields.add("path_type")
        if hit["context"] == "import":
            fields.add("suggestion")
            assert hit["suggestion"] == "suggest_rename"
        if "verified" in hit:
            fields.add("verified")
            assert hit["verified"] is True
        assert set(hit) == fields
        assert hit["match_type"] in {"exact", "lemma", "stem"}
        if hit["match_type"] == "stem":
            assert hit["status"] in {"needs_review", "reviewed"}
        if hit["status"] == "reviewed":
            assert hit["decision"] in {"keep", "replace"}
        else:
            assert hit["decision"] is None
        assert hit["context"] in {
            "text",
            "code_block",
            "inline_code",
            "link",
            "heading",
            "code_file",
            "import",
            "path",
            "config_file",
        }
        if hit["context"] == "path":
            path = REPO_ROOT / hit["file"]
            assert hit["line"] is None
            assert path.exists()
            assert hit["path_type"] == ("directory" if path.is_dir() else "file")
            assert ".git" not in Path(hit["file"]).parts
            assert Path(hit["file"]).parts[0] != "filter"
            assert hit["matched"] in path.name
        else:
            assert hit["file"] in report["files"]
            assert isinstance(hit["line"], int) and hit["line"] >= 1
        assert isinstance(hit["term"], str) and hit["term"]
        assert isinstance(hit["category"], str) and hit["category"]
        assert isinstance(hit["matched"], str) and hit["matched"]
        assert hit["status"] in {"flagged", "needs_review", "reviewed"}
        assert hit["keep"] is None or isinstance(hit["keep"], str)
        if hit["context"] != "path":
            lines = (
                (REPO_ROOT / hit["file"])
                .read_text(encoding="utf-8")
                .splitlines(keepends=True)
            )
            first_line = lines[hit["line"] - 1]
            from_start = "".join(lines[hit["line"] - 1:])
            assert any(
                from_start.startswith(hit["matched"], offset)
                for offset in range(len(first_line))
            )

    cleared = {entry.word for entry in entries if entry.status == "cleared"}
    assert not any(hit["term"] in cleared for hit in report["hits"])
    assert report["hit_count"] == len(report["hits"])
    assert sum(report["files"].values()) + len(path_hits) == report["hit_count"]
    for name in ("README.md", "SOURCES.md"):
        category_hits = [
            hit
            for hit in report["hits"]
            if hit["file"] == name and hit["context"] != "path"
        ]
        assert report["files"][name] == len(category_hits)
    assert report["counts_by_status"] == {
        status: sum(1 for hit in report["hits"] if hit["status"] == status)
        for status in ("flagged", "needs_review", "reviewed")
    }
    assert report["counts_by_match_type"] == {
        match_type: sum(1 for hit in report["hits"] if hit["match_type"] == match_type)
        for match_type in ("exact", "lemma", "stem")
    }
    assert report["notes"] == [lexicon_filter.REVIEW_NOTE, lexicon_filter.WORD_FORMS_NOTE]
    assert report["counts_by_context"] == {
        context: sum(1 for hit in report["hits"] if hit["context"] == context)
        for context in ("text", "code_block", "inline_code", "link", "heading", "code_file", "import", "path", "config_file")
    }
    assert sum(report["counts_by_context"].values()) == report["hit_count"]

    captured = capsys.readouterr()
    with capsys.disabled():
        print(
            "Repository hits: "
            f"README.md={report['files']['README.md']}, "
            f"SOURCES.md={report['files']['SOURCES.md']}"
        )
        counts = report["counts_by_status"]
        types = report["counts_by_match_type"]
        print(
            f"Repository status counts: flagged={counts['flagged']}, "
            f"needs_review={counts['needs_review']}, reviewed={counts['reviewed']}"
        )
        print(
            f"Repository match types: exact={types['exact']}, "
            f"lemma={types['lemma']}, stem={types['stem']}"
        )
        for kind in ("lemma", "stem"):
            examples = [hit for hit in report["hits"] if hit["match_type"] == kind][:5]
            for hit in examples:
                print(
                    f"example {kind}: {hit['file']}:{hit['line']} "
                    f"{hit['matched']!r} -> {hit['term']} ({hit['status']})"
                )
    assert captured.err == ""
