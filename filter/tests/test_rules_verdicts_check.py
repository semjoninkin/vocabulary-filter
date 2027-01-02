# SPDX-License-Identifier: CC0-1.0
"""Tests for the strict check of rules.yaml and verdicts.yaml.

The repository files are checked as they are, empty or populated. The strict
checks run on temporary copies of the repository with synthetic entries.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
sys.path.insert(0, str(FILTER_DIR))

import check_rules_verdicts  # noqa: E402

NL = chr(10)
EMPTY_MESSAGE = "no entries, nothing to validate"


def make_repo(tmp_path: Path, rules: str = "rules: []" + NL, verdicts: str = "verdicts: []" + NL) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy(REPO_ROOT / "words.yaml", root / "words.yaml")
    (root / "notes.md").write_text("use and tool" + NL, encoding="utf-8")
    (root / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "verdicts.yaml").write_text(verdicts, encoding="utf-8")
    return root


def check(root: Path) -> int:
    return check_rules_verdicts.main(
        [
            "--repo-root", str(root),
            "--rules", str(root / "rules.yaml"),
            "--verdicts", str(root / "verdicts.yaml"),
            "--words", str(root / "words.yaml"),
        ]
    )


def rule(rule_id: str = "r1", term: str = "use", **changes: str) -> str:
    fields = {
        "scope": "any",
        "decision": "allow",
        "reason": "Synthetic.",
        "source": "intuition",
    }
    fields.update(changes)
    lines = [f"  - id: {rule_id}", f"    term: {term}"]
    lines += [f"    {key}: {value}" for key, value in fields.items()]
    return NL.join(lines) + NL


def verdict(term: str = "use", value: str = "confirmed", scope: str = "") -> str:
    return (
        f"  - term: {term}" + NL
        + f"    verdict: {value}" + NL
        + "    reason: Synthetic." + NL
        + "    source: llm-review" + NL
        + "    date: 2027-01-01" + NL
        + scope
    )


def test_repository_files_pass_the_check(capsys: pytest.CaptureFixture[str]) -> None:
    assert check_rules_verdicts.main([]) == 0
    assert capsys.readouterr().out.strip()


def test_empty_files_have_nothing_to_validate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check(make_repo(tmp_path)) == 0
    assert EMPTY_MESSAGE in capsys.readouterr().out


def test_valid_rules_and_verdicts_pass(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        rules="rules:" + NL + rule("r1") + rule("r2", term="tool"),
        verdicts=(
            "verdicts:" + NL
            + verdict(scope="    file: notes.md" + NL + "    line: 1" + NL + "    context: text" + NL)
            + verdict(term="tool", value="false_positive")
        ),
    )
    assert check(root) == 0


@pytest.mark.parametrize(
    ("rules", "verdicts", "message"),
    [
        ("rules:" + NL + rule("r1") + rule("r1"), "verdicts: []" + NL, "duplicate rule id"),
        ("rules:" + NL + rule("r1", term="nonexistent"), "verdicts: []" + NL, "not in words.yaml"),
        ("rules:" + NL + rule("r1", scope="everywhere"), "verdicts: []" + NL, "invalid scope"),
        ("rules: []" + NL, "verdicts:" + NL + verdict(value="maybe"), "invalid verdict"),
        ("rules: []" + NL, "verdicts:" + NL + verdict(term="nonexistent"), "not in words.yaml"),
        (
            "rules: []" + NL,
            "verdicts:" + NL + verdict(scope="    file: absent.md" + NL),
            "does not exist",
        ),
        (
            "rules: []" + NL,
            "verdicts:" + NL + verdict(scope="    file: notes.md" + NL + "    line: 9" + NL),
            "no current hit matches",
        ),
        (
            "rules: []" + NL,
            "verdicts:" + NL + verdict(scope="    context: code_block" + NL),
            "no current hit matches",
        ),
        (
            "rules: []" + NL,
            "verdicts:" + NL + verdict(term="resource", scope="    file: notes.md" + NL),
            "no current hit matches",
        ),
    ],
)
def test_invalid_entries_fail(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    rules: str,
    verdicts: str,
    message: str,
) -> None:
    assert check(make_repo(tmp_path, rules=rules, verdicts=verdicts)) == 1
    assert message in capsys.readouterr().err


def test_verdict_without_source_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = (
        "verdicts:" + NL
        + "  - term: use" + NL
        + "    verdict: confirmed" + NL
        + "    reason: Synthetic." + NL
        + "    date: 2027-01-01" + NL
    )
    assert check(make_repo(tmp_path, verdicts=body)) == 1
    assert "source" in capsys.readouterr().err


def test_verdict_on_code_config_and_filter_hits_passes(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        verdicts=(
            "verdicts:" + NL
            + verdict(scope="    file: tool.py" + NL)
            + verdict(scope="    file: settings.yaml" + NL)
            + verdict(scope="    file: filter/module.py" + NL)
        ),
    )
    (root / "tool.py").write_text("use = 1" + NL, encoding="utf-8")
    (root / "settings.yaml").write_text("name: use" + NL, encoding="utf-8")
    (root / "filter").mkdir()
    (root / "filter" / "module.py").write_text("use = 1" + NL, encoding="utf-8")
    assert check(root) == 0


def test_verdict_on_repository_fixture_data_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fixture data of the filter directory stays outside the self-scan report."""
    verdicts = tmp_path / "verdicts.yaml"
    verdicts.write_text(
        "verdicts:" + NL
        + verdict(scope="    file: filter/fixtures/positive/positive.md" + NL),
        encoding="utf-8",
    )
    result = check_rules_verdicts.main(
        ["--repo-root", str(REPO_ROOT), "--verdicts", str(verdicts)]
    )
    assert result == 1
    assert "no current hit matches" in capsys.readouterr().err
