# SPDX-License-Identifier: CC0-1.0
"""Stage 1 tests for the YAML stop list and import suggestions."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
CODE = FILTER_DIR / "fixtures" / "code"
sys.path.insert(0, str(FILTER_DIR))
EMPTY_RULES = FILTER_DIR / "fixtures" / "empty" / "rules.yaml"
EMPTY_VERDICTS = FILTER_DIR / "fixtures" / "empty" / "verdicts.yaml"

import lexicon_filter  # noqa: E402


def entries() -> list[lexicon_filter.WordEntry]:
    return lexicon_filter.load_words(REPO_ROOT / "words.yaml")


def source(name: str) -> str:
    return (CODE / name).read_text(encoding="utf-8")


def test_stoplist_is_loaded_from_repository_root() -> None:
    path = REPO_ROOT / "stoplist.yaml"
    assert lexicon_filter.DEFAULT_STOPLIST_PATH == path
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) == {"keywords", "stdlib_modules"}
    assert {"class", "import", "from", "False", "None", "True", "match"} <= set(
        data["keywords"]
    )
    assert {"os", "sys", "json", "re", "resource"} <= set(data["stdlib_modules"])
    assert not any(name.startswith("_") for name in data["stdlib_modules"])
    assert lexicon_filter.load_stoplist(path) == frozenset(
        data["keywords"] + data["stdlib_modules"]
    )


def test_keywords_are_suppressed_only_in_code() -> None:
    words = lexicon_filter.load_words(CODE / "keyword_words.yaml")
    code = source("stoplist_imports.py")
    unfiltered = lexicon_filter.match_text(
        code, words, "stoplist_imports.py", code_file=True, stoplist=frozenset()
    )
    assert {"class", "None"} <= {hit["matched"] for hit in unfiltered}

    filtered = lexicon_filter.match_text(
        code, words, "stoplist_imports.py", code_file=True
    )
    assert not any(hit["matched"] in {"class", "None"} for hit in filtered)

    prose = lexicon_filter.match_text(
        source("stoplist_prose.md"), words, "stoplist_prose.md"
    )
    assert any(
        hit["matched"] == "class" and hit["context"] == "text" for hit in prose
    )


def test_stdlib_imports_are_suppressed_only_by_stoplist() -> None:
    code = source("stoplist_imports.py")
    unfiltered = lexicon_filter.match_text(
        code, entries(), "stoplist_imports.py", code_file=True, stoplist=frozenset()
    )
    resource = [hit for hit in unfiltered if hit["matched"] == "resource"]
    assert [hit["line"] for hit in resource] == [3, 4, 5]
    assert all(hit["suggestion"] == "suggest_rename" for hit in resource)

    filtered = lexicon_filter.match_text(
        code, entries(), "stoplist_imports.py", code_file=True
    )
    assert not any(hit["line"] < 15 for hit in filtered)


def test_imports_suggest_renaming_without_changing_files(tmp_path: Path) -> None:
    before = {
        name: (CODE / name).read_bytes()
        for name in ("stoplist_imports.py", "stoplist_prose.md")
    }
    output = tmp_path / "report.json"
    result = lexicon_filter.main(
        [
            "--repo-root", str(CODE),
            "--include-code",
            "--match-words",
            "--rules", str(EMPTY_RULES),
            "--verdicts", str(EMPTY_VERDICTS),
            "--out", str(output),
        ]
    )
    assert result == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    expected = json.loads((CODE / "expected.json").read_text(encoding="utf-8"))
    for name in before:
        assert [hit for hit in report["hits"] if hit["file"] == name and hit["context"] != "path"] == expected[name]
        assert (CODE / name).read_bytes() == before[name]

    suggestions = [hit for hit in report["hits"] if "suggestion" in hit]
    assert suggestions
    assert all(
        hit["context"] == "import" and hit["suggestion"] == "suggest_rename"
        for hit in suggestions
    )
    assert report["counts_by_context"]["import"] == len(suggestions)
    assert sum(report["counts_by_context"].values()) == report["hit_count"]


def test_custom_stoplist_configuration_is_used(tmp_path: Path) -> None:
    config = tmp_path / "custom.yaml"
    config.write_text(
        yaml.safe_dump({"keywords": [], "stdlib_modules": ["tool"]}),
        encoding="utf-8",
    )
    output = tmp_path / "report.json"
    assert (
        lexicon_filter.main(
            [
                "--repo-root", str(CODE),
                "--include-code",
                "--match-words",
                "--rules", str(EMPTY_RULES),
                "--verdicts", str(EMPTY_VERDICTS),
                "--stoplist", str(config),
                "--out", str(output),
            ]
        )
        == 0
    )
    hits = json.loads(output.read_text(encoding="utf-8"))["hits"]
    new_hits = [
        hit
        for hit in hits
        if hit["file"] in {"stoplist_imports.py", "stoplist_prose.md"}
    ]
    assert not any(hit["matched"] == "tool" for hit in new_hits)
    assert [
        hit["line"]
        for hit in new_hits
        if hit["file"] == "stoplist_imports.py" and hit["matched"] == "resource"
    ] == [3, 4, 5]


@pytest.mark.parametrize(
    "data",
    [
        ["resource"],
        {"keywords": []},
        {"keywords": [False], "stdlib_modules": []},
    ],
)
def test_invalid_stoplist_is_rejected(tmp_path: Path, data: object) -> None:
    config = tmp_path / "invalid.yaml"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        lexicon_filter.load_stoplist(config)


def test_report_stoplist_overlaps(capsys: pytest.CaptureFixture[str]) -> None:
    """Every stop-list entry is suppressed in code, and overlaps are listed."""
    words = entries()
    stoplist = lexicon_filter.load_stoplist(REPO_ROOT / "stoplist.yaml")
    text = chr(10).join(sorted(stoplist))
    unfiltered = lexicon_filter.match_text(
        text, words, "stoplist.yaml", code_file=True, stoplist=frozenset()
    )
    assert unfiltered
    assert (
        lexicon_filter.match_text(
            text, words, "stoplist.yaml", code_file=True, stoplist=stoplist
        )
        == []
    )
    with capsys.disabled():
        for hit in unfiltered:
            print(
                f"stop-list overlap: line {hit['line']} {hit['matched']} -> "
                f"{hit['term']} ({hit['match_type']})"
            )
