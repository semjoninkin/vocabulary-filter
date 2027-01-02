# SPDX-License-Identifier: CC0-1.0
"""Tests for the opt-in self-scan of the filter directory (--include-filter).

The filter directory is located from the installed modules, so the temporary
repositories here receive a copy of the filter directory, and the discovery
functions are pointed at that copy.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
sys.path.insert(0, str(FILTER_DIR))

import lexicon_filter  # noqa: E402
from lexer import report as report_module  # noqa: E402

NL = chr(10)


def relative(paths: list[Path], root: Path) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in paths)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A temporary repository with an isolated copy of the filter directory."""
    root = tmp_path / "repo"
    tool = root / "filter"
    (tool / "lexer").mkdir(parents=True)
    (tool / "fixtures").mkdir()
    (tool / "ci_baselines").mkdir()
    (root / "README.md").write_text("use" + NL, encoding="utf-8")
    shutil.copy(REPO_ROOT / "words.yaml", root / "words.yaml")
    (tool / "README.md").write_text("use" + NL, encoding="utf-8")
    (tool / "lexer" / "sample.py").write_text("use = 1" + NL, encoding="utf-8")
    (tool / "setup.sh").write_text("use=1" + NL, encoding="utf-8")
    (tool / "notes.txt").write_text("use" + NL, encoding="utf-8")
    (tool / "lexicons.yaml").write_text("lexicons: []" + NL, encoding="utf-8")
    (tool / "reviews.yaml").write_text("- term: use" + NL, encoding="utf-8")
    (tool / "fixtures" / "sample.md").write_text("use" + NL, encoding="utf-8")
    (tool / "fixtures" / "sample.py").write_text("use = 1" + NL, encoding="utf-8")
    (tool / "ci_baselines" / "report.json").write_text("{}" + NL, encoding="utf-8")
    monkeypatch.setattr(report_module, "tool_directory", lambda: tool.resolve())
    return root


def entries() -> list:
    return lexicon_filter.load_words(REPO_ROOT / "words.yaml")


def test_default_discovery_excludes_the_filter_directory(repo: Path) -> None:
    assert relative(lexicon_filter.find_markdown_files(repo), repo) == ["README.md"]
    everything = lexicon_filter.find_scan_files(
        repo, include_code=True, include_config=True, include_soft=True
    )
    assert not any(name.startswith("filter/") for name in relative(everything, repo))


def test_self_scan_includes_filter_code_and_documentation(repo: Path) -> None:
    found = relative(
        lexicon_filter.find_scan_files(
            repo, include_code=True, include_config=True, include_filter=True
        ),
        repo,
    )
    assert found == [
        "README.md",
        "filter/README.md",
        "filter/lexer/sample.py",
        "filter/lexicons.yaml",
        "filter/setup.sh",
        "words.yaml",
    ]


def test_self_scan_excludes_data_files(repo: Path) -> None:
    found = relative(
        lexicon_filter.find_scan_files(
            repo,
            include_code=True,
            include_config=True,
            include_soft=True,
            include_filter=True,
        ),
        repo,
    )
    assert "filter/notes.txt" in found
    assert "filter/reviews.yaml" not in found
    assert not any(
        name.startswith(("filter/fixtures/", "filter/ci_baselines/")) for name in found
    )


def test_self_scan_paths_follow_the_same_exclusions(repo: Path) -> None:
    report = lexicon_filter.build_words_report(
        repo,
        entries(),
        include_code=True,
        include_config=True,
        include_filter=True,
    )
    paths = {hit["file"] for hit in report["hits"] if hit["context"] == "path"}
    assert not any(
        name.startswith(("filter/fixtures", "filter/ci_baselines", "filter/reviews.yaml"))
        for name in paths
    )
    assert set(report["files"]) == {
        "README.md",
        "filter/README.md",
        "filter/lexer/sample.py",
        "filter/lexicons.yaml",
        "filter/setup.sh",
        "words.yaml",
    }
    assert all(not Path(hit["file"]).is_absolute() for hit in report["hits"])


def test_self_scan_report_keeps_the_default_report_fields(repo: Path) -> None:
    default = lexicon_filter.build_words_report(repo, entries())
    self_scan = lexicon_filter.build_words_report(repo, entries(), include_filter=True)
    assert set(default) == set(self_scan)
    assert "filter/README.md" in self_scan["files"]
    assert "filter/README.md" not in default["files"]


def test_command_line_option(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    output = tmp_path / "self-scan.json"
    result = lexicon_filter.main(
        [
            "--repo-root", str(repo),
            "--words", str(REPO_ROOT / "words.yaml"),
            "--include-code", "--include-config", "--include-filter",
            "--out", str(output), "--match-words",
        ]
    )
    assert result == 0
    files = json.loads(output.read_text(encoding="utf-8"))["files"]
    assert "filter/lexer/sample.py" in files
    assert "filter/fixtures/sample.py" not in files

    dry_output = tmp_path / "self-scan-dry.json"
    assert lexicon_filter.main(
        ["--repo-root", str(repo), "--include-filter", "--out", str(dry_output), "--dry-run"]
    ) == 0
    assert json.loads(dry_output.read_text(encoding="utf-8"))["markdown_files"] == 2


def test_repository_default_still_excludes_filter() -> None:
    report = lexicon_filter.build_words_report(
        REPO_ROOT, entries(), include_code=True, include_config=True, include_soft=True
    )
    assert not any(name.startswith("filter/") for name in report["files"])


def test_repository_self_scan_covers_filter_sources() -> None:
    files = relative(
        lexicon_filter.find_scan_files(
            REPO_ROOT, include_code=True, include_config=True, include_filter=True
        ),
        REPO_ROOT,
    )
    assert "filter/README.md" in files
    assert "filter/lexicon_filter.py" in files
    assert "filter/lexicons.yaml" in files
    assert "filter/reviews.yaml" not in files
    assert not any(
        name.startswith(("filter/fixtures/", "filter/ci_baselines/")) for name in files
    )
