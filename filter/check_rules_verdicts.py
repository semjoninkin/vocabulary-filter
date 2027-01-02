#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Strict check of the repository rules.yaml and verdicts.yaml.

Input: rules.yaml, verdicts.yaml, and words.yaml of the repository, and the
repository root that the verdicts refer to.
Output: exit status 0 when both lists are empty, with the message
"no entries, nothing to validate", or when every entry passes the strict
checks. Otherwise exit status 1 with one message per problem.
The schema checks come from the filter loaders: unique rule ids,
known fields and values, and terms that are entries of words.yaml. In
addition, the file of every verdict exists under the repository root, and
every verdict matches at least one hit of a fresh self-scan word report
built without rules and verdicts. That report covers the Markdown files, the
Python files, the configuration files (YAML, shell, Dockerfiles), and the
filter directory itself, except the self-scan data exclusions. Depends on the standard library, PyYAML,
and the filter modules.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

FILTER_DIR = Path(__file__).resolve().parent
REPO_ROOT = FILTER_DIR.parent
sys.path.insert(0, str(FILTER_DIR))

import yaml  # noqa: E402
from lexer.matching import load_words  # noqa: E402
from lexer.report import build_words_report  # noqa: E402
from lexer.rules import DEFAULT_RULES_PATH, load_rules  # noqa: E402
from lexer.verdicts import DEFAULT_VERDICTS_PATH, load_verdicts  # noqa: E402

EMPTY_RULES = FILTER_DIR / "fixtures" / "empty" / "rules.yaml"


def count_entries(path: Path, key: str) -> int:
    """Return the number of entries under key, or 0 when the file is missing."""
    if not path.exists():
        return 0
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: invalid YAML: {error}") from error
    if not isinstance(data, dict):
        return 0
    items = data.get(key)
    return len(items) if isinstance(items, list) else 0


def fresh_hits(root: Path, words_path: Path) -> list[dict]:
    """Return the hits of a self-scan word report without rules and verdicts.

    The report covers Markdown, Python, and configuration files, and the
    filter directory itself.
    """
    report = build_words_report(
        root,
        load_words(words_path),
        include_code=True,
        include_config=True,
        include_filter=True,
        rules_path=EMPTY_RULES,
    )
    return list(report["hits"])


def check_verdict_targets(root: Path, verdicts: list, hits: list[dict]) -> list[str]:
    """Return the problems of verdicts that point at files or hits."""
    problems: list[str] = []
    for index, verdict in enumerate(verdicts, start=1):
        where = f"verdict {index} ({verdict.term})"
        if verdict.file is not None:
            verdict_path = Path(verdict.file)
            if verdict_path.is_absolute() or ".." in verdict_path.parts:
                problems.append(f"{where}: file {verdict.file!r} is not relative to the repository root")
            elif not (root / verdict_path).is_file():
                problems.append(f"{where}: file {verdict.file!r} does not exist")
                continue
        if not any(verdict.matches(hit) for hit in hits):
            scope = ", ".join(
                f"{name} {getattr(verdict, name)!r}"
                for name in ("file", "line", "context")
                if getattr(verdict, name) is not None
            )
            problems.append(
                f"{where}: no current hit matches"
                + (f" ({scope})" if scope else "")
            )
    return problems


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Strictly check rules.yaml and verdicts.yaml when they have entries."
    )
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES_PATH)
    parser.add_argument("--verdicts", type=Path, default=DEFAULT_VERDICTS_PATH)
    parser.add_argument("--words", type=Path, default=REPO_ROOT / "words.yaml")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        rule_count = count_entries(args.rules, "rules")
        verdict_count = count_entries(args.verdicts, "verdicts")
        if rule_count == 0 and verdict_count == 0:
            # The loaders still reject a file whose structure is invalid.
            terms = {entry.word for entry in load_words(args.words)}
            load_rules(args.rules, terms)
            load_verdicts(args.verdicts, terms)
            print("rules.yaml and verdicts.yaml: no entries, nothing to validate.")
            return 0

        problems: list[str] = []
        terms = {entry.word for entry in load_words(args.words)}
        rules: list = []
        verdicts: list = []
        try:
            rules = load_rules(args.rules, terms)
        except ValueError as error:
            problems.append(str(error))
        try:
            verdicts = load_verdicts(args.verdicts, terms)
        except ValueError as error:
            problems.append(str(error))
        if verdicts:
            problems += check_verdict_targets(
                args.repo_root, verdicts, fresh_hits(args.repo_root, args.words)
            )
    except ValueError as error:
        problems = [str(error)]

    if problems:
        for problem in problems:
            print(f"Invalid entry: {problem}", file=sys.stderr)
        return 1
    print(
        f"rules.yaml and verdicts.yaml are valid: {len(rules)} rules, "
        f"{len(verdicts)} verdicts."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
