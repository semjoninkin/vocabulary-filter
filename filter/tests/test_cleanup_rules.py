# SPDX-License-Identifier: CC0-1.0
"""Tests for the cleanup rules in report mode.

The rules come from the synthetic fixture filter/fixtures/rules/rules.yaml.
The cleanup pass records its outcome on a hit and never changes the hit status.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

FILTER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FILTER_DIR.parent
RULES = FILTER_DIR / "fixtures" / "rules" / "rules.yaml"
sys.path.insert(0, str(FILTER_DIR))

import lexicon_filter  # noqa: E402
from lexer.definitions import load_passes  # noqa: E402
from lexer.rules import load_rules  # noqa: E402
from lexer.strategy import PassContext, run_passes  # noqa: E402

NL = chr(10)


def entries() -> list[lexicon_filter.WordEntry]:
    return lexicon_filter.load_words(REPO_ROOT / "words.yaml")


def terms() -> set[str]:
    return {entry.word for entry in entries()}


def write_rules(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text("# synthetic" + NL + "rules:" + NL + body, encoding="utf-8")
    return path


def rule(rule_id: str = "r1", **changes: str) -> str:
    fields = {
        "id": rule_id,
        "term": "use",
        "scope": "any",
        "decision": "allow",
        "reason": "Synthetic.",
        "source": "intuition",
    }
    fields.update(changes)
    lines = [f"  - id: {fields.pop('id')}"]
    lines += [f"    {key}: {value}" for key, value in fields.items()]
    return NL.join(lines) + NL


def content_hits(report: dict, name: str) -> list[dict]:
    return [
        hit
        for hit in report["hits"]
        if hit["file"] == name and hit["context"] != "path"
    ]


def scan(root: Path, rules: Path | None = RULES, **options: bool) -> dict:
    report = lexicon_filter.build_words_report(
        root, entries(), rules_path=rules, **options
    )
    apply_passes(report, rules)
    return report


def apply_passes(report: dict, rules: Path | None) -> None:
    loaded = load_rules(
        RULES if rules is None else rules, terms()
    )
    definitions = [item for item in load_passes() if item.kind != "verification"]
    run_passes(definitions, report["hits"], PassContext(rules=loaded))


def test_repository_rules_file_loads_with_a_valid_schema() -> None:
    # The repository rules may be empty or populated; the loader validates them.
    rules = load_rules(REPO_ROOT / "rules.yaml", terms())
    assert isinstance(rules, list)


def test_fixture_rules_load() -> None:
    rules = load_rules(RULES, terms())
    assert [item.id for item in rules] == [
        "use-allow-prose",
        "use-deny-import",
        "tool-allow-call",
        "resource-deny-config",
        "use-deny-retired",
    ]
    assert rules[-1].retired == "2026-12-31"


def test_missing_rules_file_means_no_rules(tmp_path: Path) -> None:
    assert load_rules(tmp_path / "absent.yaml", terms()) == []


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (rule() + rule(), "duplicate rule id"),
        (rule(term="nonexistent"), "not in words.yaml"),
        (rule(scope="everywhere"), "invalid scope"),
        (rule(decision="maybe"), "invalid decision"),
        (rule(before="'('"), "invalid before expression"),
        (rule(after="'['"), "invalid after expression"),
        (rule(retired="yesterday"), "invalid retired date"),
        (rule(extra="x"), "unknown fields"),
        ("  - term: use" + NL, "no valid id"),
        (rule(reason="''"), "no valid reason"),
    ],
)
def test_invalid_rules_are_rejected(tmp_path: Path, body: str, message: str) -> None:
    path = write_rules(tmp_path, body)
    with pytest.raises(ValueError, match=message):
        load_rules(path, terms())


def test_rules_must_be_a_mapping_with_rules(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    path.write_text("- id: r1" + NL, encoding="utf-8")
    with pytest.raises(ValueError, match="single key rules"):
        load_rules(path, terms())


def test_invalid_rules_stop_the_command_line(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("use" + NL, encoding="utf-8")
    rules = write_rules(tmp_path, rule(scope="everywhere"))
    result = lexicon_filter.main(
        [
            "--repo-root", str(tmp_path),
            "--out", str(tmp_path / "report.json"),
            "--match-words",
            "--rules", str(rules),
        ]
    )
    assert result == 1


def test_deny_beats_allow_and_retired_rules_are_ignored(tmp_path: Path) -> None:
    (tmp_path / "script.py").write_text(
        "import use" + NL + "x = use" + NL, encoding="utf-8"
    )
    report = scan(tmp_path, include_code=True)
    hits = content_hits(report, "script.py")
    assert [hit["line"] for hit in hits] == [1, 2]
    # The retired deny rule for any scope does not apply, and the prose
    # allow rule does not cover code, so the plain code hit has no outcome.
    assert "cleanup_before" not in hits[1]
    both = write_rules(
        tmp_path,
        rule("allow-any", decision="allow")
        + rule("deny-code", scope="code", decision="deny"),
    )
    report = scan(tmp_path, rules=both, include_code=True)
    hits = content_hits(report, "script.py")
    assert all(
        hit["cleanup_before"] == {"decision": "deny", "rules": ["deny-code"]} for hit in hits
    )


def test_before_and_after_expressions(tmp_path: Path) -> None:
    (tmp_path / "script.py").write_text(
        "import use" + NL + "x = use" + NL, encoding="utf-8"
    )
    (tmp_path / "notes.md").write_text(
        "tool(x) and a tool" + NL, encoding="utf-8"
    )
    report = scan(tmp_path, include_code=True)
    code = content_hits(report, "script.py")
    assert code[0]["cleanup_before"] == {"decision": "deny", "rules": ["use-deny-import"]}
    prose = content_hits(report, "notes.md")
    tools = [hit for hit in prose if hit["term"] == "tool"]
    assert len(tools) == 2
    assert tools[0]["cleanup_before"] == {"decision": "allow", "rules": ["tool-allow-call"]}
    assert "cleanup_before" not in tools[1]


def test_scope_separates_prose_code_and_config(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text(
        "use in prose" + NL + NL + "```" + NL + "use" + NL + "```" + NL,
        encoding="utf-8",
    )
    (tmp_path / "settings.yaml").write_text("resource: 1" + NL, encoding="utf-8")
    report = scan(tmp_path, include_config=True)
    prose = content_hits(report, "notes.md")
    assert [(hit["context"], hit.get("cleanup_before")) for hit in prose] == [
        ("text", {"decision": "allow", "rules": ["use-allow-prose"]}),
        ("code_block", None),
    ]
    config = content_hits(report, "settings.yaml")
    assert config
    assert all(
        hit["cleanup_before"] == {"decision": "deny", "rules": ["resource-deny-config"]}
        for hit in config
    )


def test_report_mode_keeps_statuses_and_empty_rules_keep_the_report(
    tmp_path: Path,
) -> None:
    (tmp_path / "notes.md").write_text("use and tool(x)" + NL, encoding="utf-8")
    (tmp_path / "script.py").write_text("import use" + NL, encoding="utf-8")
    plain = scan(tmp_path, rules=tmp_path / "absent.yaml", include_code=True)
    ruled = scan(tmp_path, include_code=True)
    assert any("cleanup_before" in hit for hit in ruled["hits"])
    stripped = [
        {key: value for key, value in hit.items() if key not in ("cleanup_before", "cleanup_after")}
        for hit in ruled["hits"]
    ]
    assert stripped == plain["hits"]
    assert {key: value for key, value in ruled.items() if key != "hits"} == {
        key: value for key, value in plain.items() if key != "hits"
    }
    assert all(hit["status"] == "needs_review" for hit in ruled["hits"])
    assert ruled["counts_by_status"] == plain["counts_by_status"]


def test_recorded_review_still_marks_reviewed(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("use" + NL, encoding="utf-8")
    reviews = [
        lexicon_filter.Review("use", "notes.md", "use", "keep", None),
    ]
    report = lexicon_filter.build_words_report(
        tmp_path, entries(), reviews, rules_path=RULES
    )
    apply_passes(report, RULES)
    hits = content_hits(report, "notes.md")
    assert hits[0]["status"] == "reviewed"
    assert hits[0]["cleanup_before"] == {"decision": "allow", "rules": ["use-allow-prose"]}
