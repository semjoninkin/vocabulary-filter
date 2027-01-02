# SPDX-License-Identifier: CC0-1.0
"""Stage 1 tests for opt-in soft-mode scanning of unsupported file types."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
SOFT = FILTER_DIR / "fixtures" / "soft"
CONFIG = FILTER_DIR / "fixtures" / "config"
sys.path.insert(0, str(FILTER_DIR))
EMPTY_RULES = FILTER_DIR / "fixtures" / "empty" / "rules.yaml"
EMPTY_VERDICTS = FILTER_DIR / "fixtures" / "empty" / "verdicts.yaml"

import lexicon_filter  # noqa: E402
from lexer.soft import SOFT_WARNING  # noqa: E402


def entries() -> list[lexicon_filter.WordEntry]:
    return lexicon_filter.load_words(REPO_ROOT / "words.yaml")


@pytest.fixture
def soft_copy(tmp_path: Path) -> Path:
    """Copy fixture inputs without the expected-results file, which is also unsupported."""
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    for path in SOFT.iterdir():
        if path.name != "expected.json":
            shutil.copyfile(path, input_dir / path.name)
    return input_dir


def test_soft_fixtures_match_expected(
    soft_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expected = json.loads((SOFT / "expected.json").read_text(encoding="utf-8"))
    report = lexicon_filter.build_words_report(soft_copy, entries(), include_soft=True)
    assert report["files"] == expected["files"]
    assert report["skipped_binary_files"] == expected["skipped_binary_files"]
    assert report["hits"] == expected["hits"]
    with capsys.disabled():
        for hit in report["hits"]:
            print(
                f"soft hit: {hit['file']}:{hit['line']} {hit['matched']!r} -> "
                f"{hit['term']} {hit['match_type']} {hit['status']} {hit['mode']}"
            )


def test_soft_scanning_is_opt_in(soft_copy: Path) -> None:
    default = lexicon_filter.build_words_report(soft_copy, entries())
    assert default["files"] == {}
    assert default["hits"] == []
    assert "skipped_binary_files" not in default
    combined = lexicon_filter.build_words_report(
        soft_copy, entries(), include_code=True, include_config=True
    )
    assert combined["files"] == {}

    config = lexicon_filter.build_words_report(CONFIG, entries(), include_config=True)
    assert "unscanned.txt" not in config["files"]
    with_soft = lexicon_filter.build_words_report(
        CONFIG, entries(), include_config=True, include_soft=True
    )
    text_hits = [hit for hit in with_soft["hits"] if hit["file"] == "unscanned.txt"]
    assert text_hits
    assert all(hit["mode"] == "soft" for hit in text_hits)


def test_invalid_utf8_and_nul_files_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "nul.txt").write_bytes(b"tool" + bytes([0]))
    (tmp_path / "invalid.cfg").write_bytes(bytes([255, 254]) + b"tool")
    (tmp_path / "truncated").write_bytes(bytes([226, 130]))
    (tmp_path / "valid.txt").write_bytes("tool café".encode("utf-8"))
    (tmp_path / "empty").write_bytes(b"")
    report = lexicon_filter.build_words_report(tmp_path, entries(), include_soft=True)
    assert report["skipped_binary_files"] == 3
    assert report["files"] == {"empty": 0, "valid.txt": 1}
    assert [hit["file"] for hit in report["hits"]] == ["valid.txt"]


def test_formal_types_are_never_soft(tmp_path: Path) -> None:
    for name in ("notes.md", "script.py", "settings.yaml", "run.sh", "Dockerfile", "plain.txt"):
        (tmp_path / name).write_text("tool", encoding="utf-8")

    soft = lexicon_filter.build_words_report(tmp_path, entries(), include_soft=True)
    assert list(soft["files"]) == ["notes.md", "plain.txt"]

    both = lexicon_filter.build_words_report(
        tmp_path,
        entries(),
        include_code=True,
        include_config=True,
        include_soft=True,
    )
    content = {hit["file"]: hit for hit in both["hits"] if hit["context"] != "path"}
    assert {name: hit["file_type"] for name, hit in content.items()} == {
        "Dockerfile": "dockerfile",
        "notes.md": "markdown",
        "plain.txt": "other",
        "run.sh": "shell",
        "script.py": "python",
        "settings.yaml": "yaml",
    }
    for name, hit in content.items():
        if name == "plain.txt":
            assert hit["mode"] == "soft"
            assert hit["warning"] == SOFT_WARNING
            assert hit["status"] == "needs_review"
        else:
            assert "mode" not in hit
            assert "warning" not in hit
            assert hit["status"] == "needs_review"


def test_soft_mode_uses_markdown_pipeline(tmp_path: Path) -> None:
    fence = chr(96) * 3
    text = chr(10).join(
        [
            "# tool",
            "",
            "Several resources are finite.",
            "",
            fence,
            "resource",
            fence,
            "",
        ]
    )
    (tmp_path / "notes.md").write_text(text, encoding="utf-8")
    (tmp_path / "notes.txt").write_text(text, encoding="utf-8")
    report = lexicon_filter.build_words_report(tmp_path, entries(), include_soft=True)

    def comparable(name: str) -> list[tuple]:
        return [
            (hit["line"], hit["term"], hit["matched"], hit["context"], hit["match_type"])
            for hit in report["hits"]
            if hit["file"] == name and hit["context"] != "path"
        ]

    assert comparable("notes.md")
    assert comparable("notes.txt") == comparable("notes.md")
    assert all(
        hit["status"] == "needs_review"
        for hit in report["hits"]
        if hit["file"] == "notes.txt"
    )


def test_soft_hits_accept_review_decisions(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("tool" + chr(10) + "asset", encoding="utf-8")
    review = lexicon_filter.Review("tool", "notes.txt", "tool", "keep", "Checked manually.")
    report = lexicon_filter.build_words_report(
        tmp_path, entries(), reviews=[review], include_soft=True
    )
    hits = {hit["term"]: hit for hit in report["hits"]}
    assert hits["tool"]["status"] == "reviewed"
    assert hits["tool"]["decision"] == "keep"
    assert hits["tool"]["review_note"] == "Checked manually."
    assert hits["tool"]["mode"] == "soft"
    assert hits["tool"]["warning"] == SOFT_WARNING
    assert hits["asset"]["status"] == "needs_review"
    assert report["counts_by_status"] == {"flagged": 0, "needs_review": 1, "reviewed": 1}


@pytest.mark.parametrize("use_git", [False, True])
def test_soft_exclusions(tmp_path: Path, use_git: bool) -> None:
    if use_git:
        subprocess.run(
            ["git", "init", "-q", str(tmp_path)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    (tmp_path / ".gitignore").write_text(
        "ignored-data/" + chr(10) + "*.ignored" + chr(10), encoding="utf-8"
    )
    names = [
        "kept.txt",
        "nested/kept",
        ".git/hidden.txt",
        ".cache/hidden.txt",
        "__pycache__/hidden.txt",
        ".pytest_cache/hidden.txt",
        "ignored-data/hidden.txt",
        "hidden.ignored",
    ]
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes([0]) if name != "kept.txt" and name != "nested/kept" else b"tool")
    (tmp_path / "link.txt").symlink_to(tmp_path / "kept.txt")

    report = lexicon_filter.build_words_report(tmp_path, entries(), include_soft=True)
    assert sorted(report["files"]) == [".gitignore", "kept.txt", "nested/kept"]
    assert report["skipped_binary_files"] == 0


def test_soft_repository_scan_excludes_filter() -> None:
    files = lexicon_filter.find_scan_files(REPO_ROOT, include_soft=True)
    relative = [path.relative_to(REPO_ROOT).as_posix() for path in files]
    assert "LICENSE" in relative
    assert not any(Path(name).parts[0] in {"filter", ".git"} for name in relative)
    assert "lexicon_report.json" not in relative


def test_soft_command_line(
    soft_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expected = json.loads((SOFT / "expected.json").read_text(encoding="utf-8"))
    before = {path.name: path.read_bytes() for path in soft_copy.iterdir()}
    output = soft_copy / "report.json"
    common = ["--repo-root", str(soft_copy), "--include-soft", "--out", str(output)]

    assert lexicon_filter.main(common + ["--match-words", "--rules", str(EMPTY_RULES), "--verdicts", str(EMPTY_VERDICTS)]) == 0
    first = output.read_bytes()
    report = json.loads(first)
    assert report["hits"] == expected["hits"]
    assert report["skipped_binary_files"] == 1
    printed = capsys.readouterr().out
    assert "Soft-mode files: 4" in printed
    assert "Skipped binary files: 1" in printed

    # A previous output report inside the scan root is not scanned again.
    assert lexicon_filter.main(common + ["--match-words", "--rules", str(EMPTY_RULES), "--verdicts", str(EMPTY_VERDICTS)]) == 0
    assert output.read_bytes() == first
    capsys.readouterr()

    output.unlink()
    assert lexicon_filter.main(common + ["--include-code", "--dry-run"]) == 0
    listed = capsys.readouterr().out.splitlines()
    assert "Python files: 0" in listed
    assert "Soft-mode files: 4" in listed
    assert "Skipped binary files: 1" in listed
    assert "image.png" not in listed
    assert json.loads(output.read_text(encoding="utf-8"))["skipped_binary_files"] == 1
    output.unlink()
    assert before == {path.name: path.read_bytes() for path in soft_copy.iterdir()}
