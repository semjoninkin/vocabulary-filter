# SPDX-License-Identifier: CC0-1.0
"""Stage 1 tests for opt-in scanning of configuration and script files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
CONFIG = FILTER_DIR / "fixtures" / "config"
sys.path.insert(0, str(FILTER_DIR))
EMPTY_RULES = FILTER_DIR / "fixtures" / "empty" / "rules.yaml"
EMPTY_VERDICTS = FILTER_DIR / "fixtures" / "empty" / "verdicts.yaml"

import lexicon_filter  # noqa: E402
from content_report import content_only  # noqa: E402
from lexer.file_types import detect_file_type  # noqa: E402


def entries() -> list[lexicon_filter.WordEntry]:
    return lexicon_filter.load_words(REPO_ROOT / "words.yaml")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("notes.md", "markdown"),
        ("script.py", "python"),
        ("settings.yaml", "yaml"),
        ("settings.yml", "yaml"),
        ("run.sh", "shell"),
        ("run.bash", "shell"),
        ("Dockerfile", "dockerfile"),
        ("Dockerfile.dev", "dockerfile"),
        ("build.Dockerfile", "dockerfile"),
        ("notes.txt", None),
        ("Dockerfile.txt", None),
        ("data.json", None),
        ("dockerfile", None),
    ],
)
def test_file_type_detection(name: str, expected: str | None) -> None:
    assert detect_file_type(name) == expected


def test_config_fixtures_match_expected(capsys: pytest.CaptureFixture[str]) -> None:
    expected = json.loads((CONFIG / "expected.json").read_text(encoding="utf-8"))
    report = lexicon_filter.build_words_report(CONFIG, entries(), include_config=True)
    wanted = [hit for name in sorted(expected) for hit in expected[name]]
    assert list(report["files"]) == sorted(expected)
    assert report["hits"] == wanted
    assert report["counts_by_context"]["config_file"] == len(wanted)
    assert "unscanned.txt" not in report["files"]
    assert not any(hit["file"] == "unscanned.txt" for hit in report["hits"])
    assert report["files"]["negative.bash"] == 0
    with capsys.disabled():
        for hit in report["hits"]:
            print(
                f"config hit: {hit['file']}:{hit['line']} {hit['matched']!r} -> "
                f"{hit['term']} {hit['match_type']} {hit['status']} {hit['file_type']}"
            )


def test_config_scanning_is_independent_opt_in(tmp_path: Path) -> None:
    assert lexicon_filter.build_words_report(CONFIG, entries())["files"] == {}
    assert (
        lexicon_filter.build_words_report(CONFIG, entries(), include_code=True)["files"]
        == {}
    )

    (tmp_path / "notes.md").write_text("tool", encoding="utf-8")
    (tmp_path / "script.py").write_text("tool", encoding="utf-8")
    (tmp_path / "settings.yaml").write_text("item: tool", encoding="utf-8")
    (tmp_path / "tool-script.sh").write_text("tool", encoding="utf-8")
    (tmp_path / "service.Dockerfile").write_text("# tool", encoding="utf-8")
    (tmp_path / "Dockerfile.dev").write_text("# tool", encoding="utf-8")
    (tmp_path / "tool.txt").write_bytes(bytes([255, 254]))

    names = lambda files: [path.name for path in files]
    assert names(lexicon_filter.find_scan_files(tmp_path)) == ["notes.md"]
    assert names(lexicon_filter.find_scan_files(tmp_path, include_code=True)) == [
        "notes.md",
        "script.py",
    ]
    both = lexicon_filter.build_words_report(
        tmp_path, entries(), include_code=True, include_config=True
    )
    assert list(both["files"]) == [
        "Dockerfile.dev",
        "notes.md",
        "script.py",
        "service.Dockerfile",
        "settings.yaml",
        "tool-script.sh",
    ]
    content_types = {
        hit["file"]: hit["file_type"]
        for hit in both["hits"]
        if hit["context"] != "path"
    }
    assert content_types == {
        "Dockerfile.dev": "dockerfile",
        "notes.md": "markdown",
        "script.py": "python",
        "service.Dockerfile": "dockerfile",
        "settings.yaml": "yaml",
        "tool-script.sh": "shell",
    }
    path_types = {
        hit["file"]: hit["file_type"]
        for hit in both["hits"]
        if hit["context"] == "path"
    }
    assert path_types == {"tool-script.sh": "shell", "tool.txt": "other"}


def test_config_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    output = tmp_path / "report.json"
    before = {path.name: path.read_bytes() for path in CONFIG.iterdir()}
    result = lexicon_filter.main(
        [
            "--repo-root", str(CONFIG),
            "--include-config",
            "--match-words",
            "--rules", str(EMPTY_RULES),
            "--verdicts", str(EMPTY_VERDICTS),
            "--out", str(output),
        ]
    )
    assert result == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    expected = json.loads((CONFIG / "expected.json").read_text(encoding="utf-8"))
    assert report["hits"] == [hit for name in sorted(expected) for hit in expected[name]]
    assert "Configuration files: 6" in capsys.readouterr().out
    assert before == {path.name: path.read_bytes() for path in CONFIG.iterdir()}

    dry = lexicon_filter.main(
        [
            "--repo-root", str(CONFIG),
            "--include-config",
            "--dry-run",
            "--out", str(output),
        ]
    )
    assert dry == 0
    listed = capsys.readouterr().out.splitlines()
    assert "Configuration files: 6" in listed
    assert "unscanned.txt" not in listed


def test_config_hits_are_not_removed_by_zero_counter_projection() -> None:
    report = lexicon_filter.build_words_report(CONFIG, entries(), include_config=True)
    projected = content_only(report)
    assert len(projected["hits"]) == len(report["hits"])
    assert projected["counts_by_context"]["config_file"] == len(report["hits"])
    assert all("file_type" not in hit for hit in projected["hits"])
