# SPDX-License-Identifier: CC0-1.0
"""Cleanup pass of the dharma filter: deterministic rules in report mode.

Input: the path of rules.yaml, the canonical terms of words.yaml, and the
hits of a stage 1 report together with the text around each hit.
Output: validated rules, and a recorded cleanup outcome on each hit that at
least one rule matches. The checks are literal: the term, the scope, and
optional regular expressions on the text left and right of the match on the
same line. No model and no part-of-speech analysis take part. Report mode
means that the outcome is only recorded; the status of a hit is not changed.
Depends on matching (for the text around each hit) and PyYAML.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .matching import HIT_SURROUNDINGS

DEFAULT_RULES_PATH = Path(__file__).resolve().parent.parent.parent / "rules.yaml"
SCOPES = ("code", "prose", "config", "any")
DECISIONS = ("allow", "deny")
REQUIRED_FIELDS = ("id", "term", "scope", "decision", "reason", "source")
OPTIONAL_FIELDS = ("before", "after", "retired")
CODE_CONTEXTS = ("code_file", "code_block", "inline_code", "import")
PROSE_CONTEXTS = ("text", "link", "heading")


@dataclass(frozen=True)
class Rule:
    """A validated cleanup rule."""

    id: str
    term: str
    scope: str
    decision: str
    reason: str
    source: str
    before: re.Pattern[str] | None
    after: re.Pattern[str] | None
    retired: str | None


def _compile(path: Path, rule_id: str, field: str, value: object) -> re.Pattern[str] | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValueError(f"{path}: rule {rule_id!r} has a non-text {field} expression")
    try:
        return re.compile(value)
    except re.error as error:
        raise ValueError(
            f"{path}: rule {rule_id!r} has an invalid {field} expression: {error}"
        ) from error


def load_rules(path: Path, terms: set[str]) -> list[Rule]:
    """Load and validate rules.yaml against the canonical terms of words.yaml.

    A missing file means that there are no rules. The file is a mapping with
    one key, rules, whose value is a list of rule mappings.
    """
    import yaml

    path = Path(path)
    if not path.exists():
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: invalid YAML: {error}") from error
    if data is None:
        return []
    if not isinstance(data, dict) or set(data) != {"rules"}:
        raise ValueError(f"{path}: expected a mapping with the single key rules")
    items = data["rules"]
    if items is None:
        items = []
    if not isinstance(items, list):
        raise ValueError(f"{path}: expected a list for rules")

    rules: list[Rule] = []
    seen: set[str] = set()
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"{path}: rule {index} is not a mapping")
        rule_id = item.get("id")
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ValueError(f"{path}: rule {index} has no valid id")
        if rule_id in seen:
            raise ValueError(f"{path}: duplicate rule id {rule_id!r}")
        seen.add(rule_id)
        unknown = sorted(set(item) - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS))
        if unknown:
            raise ValueError(f"{path}: rule {rule_id!r} has unknown fields {unknown}")
        for field in REQUIRED_FIELDS:
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{path}: rule {rule_id!r} has no valid {field}")
        term = item["term"]
        if term not in terms:
            raise ValueError(f"{path}: rule {rule_id!r} has term {term!r}, which is not in words.yaml")
        if item["scope"] not in SCOPES:
            raise ValueError(f"{path}: rule {rule_id!r} has invalid scope {item['scope']!r}")
        if item["decision"] not in DECISIONS:
            raise ValueError(
                f"{path}: rule {rule_id!r} has invalid decision {item['decision']!r}"
            )
        retired = item.get("retired")
        if retired is not None:
            if isinstance(retired, datetime.datetime):
                retired = retired.date()
            if isinstance(retired, datetime.date):
                retired = retired.isoformat()
            if not isinstance(retired, str):
                raise ValueError(f"{path}: rule {rule_id!r} has an invalid retired date")
            try:
                datetime.date.fromisoformat(retired)
            except ValueError as error:
                raise ValueError(
                    f"{path}: rule {rule_id!r} has an invalid retired date {retired!r}"
                ) from error
        rules.append(
            Rule(
                id=rule_id,
                term=term,
                scope=item["scope"],
                decision=item["decision"],
                reason=item["reason"],
                source=item["source"],
                before=_compile(path, rule_id, "before", item.get("before")),
                after=_compile(path, rule_id, "after", item.get("after")),
                retired=retired,
            )
        )
    return rules


def scope_matches(scope: str, hit: dict[str, Any]) -> bool:
    """Return whether a rule scope covers the hit.

    code covers Python source and code in Markdown (code blocks, inline code,
    and import statements). prose covers Markdown text, links, and headings,
    but not soft-mode files. config covers YAML, shell, and Dockerfile files.
    any covers every hit, including file and directory names and soft-mode
    files.
    """
    if scope == "any":
        return True
    context = hit["context"]
    if scope == "code":
        return context in CODE_CONTEXTS
    if scope == "config":
        return context == "config_file"
    if scope == "prose":
        return context in PROSE_CONTEXTS and hit.get("mode") != "soft"
    return False


def rule_matches(rule: Rule, hit: dict[str, Any]) -> bool:
    """Return whether an active rule matches the hit."""
    if rule.retired is not None or rule.term != hit["term"]:
        return False
    if not scope_matches(rule.scope, hit):
        return False
    if rule.before is None and rule.after is None:
        return True
    surroundings = HIT_SURROUNDINGS.get(id(hit))
    if surroundings is None:
        return False
    left, right = surroundings
    if rule.before is not None and rule.before.search(left) is None:
        return False
    if rule.after is not None and rule.after.search(right) is None:
        return False
    return True


def evaluate_hit(hit: dict[str, Any], rules: list[Rule]) -> dict[str, Any] | None:
    """Return the cleanup outcome for one hit, or None when no rule matches.

    Any matching deny rule gives deny; otherwise any matching allow rule
    gives allow. The recorded rule ids are those of the deciding rules, in
    the order of rules.yaml.
    """
    matched = [rule for rule in rules if rule_matches(rule, hit)]
    if not matched:
        return None
    decision = "deny" if any(rule.decision == "deny" for rule in matched) else "allow"
    return {
        "decision": decision,
        "rules": [rule.id for rule in matched if rule.decision == decision],
    }


def record_cleanup(
    hits: list[dict[str, Any]], rules: list[Rule], key: str = "cleanup"
) -> None:
    """Record cleanup outcomes on hits under key, without changing their status."""
    active = [rule for rule in rules if rule.retired is None]
    if not active:
        return
    for hit in hits:
        outcome = evaluate_hit(hit, active)
        if outcome is not None:
            hit[key] = outcome
