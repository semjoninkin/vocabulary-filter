# SPDX-License-Identifier: CC0-1.0
"""Verdicts of the verification pass, read from verdicts.yaml.

Input: the path of verdicts.yaml and the canonical terms of words.yaml.
Output: the validated verdicts, in file order.
The verdicts are produced by an LLM review. Depends on the standard library
and PyYAML.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path

DEFAULT_VERDICTS_PATH = Path(__file__).resolve().parent.parent.parent / "verdicts.yaml"
VERDICTS = ("false_positive", "confirmed")
REQUIRED_FIELDS = ("term", "verdict", "reason", "source", "date")
SCOPE_FIELDS = ("file", "line", "context")


@dataclass(frozen=True)
class Verdict:
    """A validated verdict for a term, optionally limited to a scope."""

    term: str
    verdict: str
    reason: str
    source: str
    date: str
    file: str | None
    line: int | None
    context: str | None

    def matches(self, hit: dict) -> bool:
        """Return whether the verdict applies to the hit."""
        if hit["term"] != self.term:
            return False
        if self.file is not None and hit["file"] != self.file:
            return False
        if self.line is not None and hit.get("line") != self.line:
            return False
        if self.context is not None and hit["context"] != self.context:
            return False
        return True

    @property
    def specificity(self) -> int:
        return sum(value is not None for value in (self.file, self.line, self.context))


def load_verdicts(path: Path, terms: set[str]) -> list[Verdict]:
    """Load and validate verdicts.yaml. A missing file means no verdicts."""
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
    if not isinstance(data, dict) or set(data) != {"verdicts"}:
        raise ValueError(f"{path}: expected a mapping with the single key verdicts")
    items = data["verdicts"]
    if items is None:
        items = []
    if not isinstance(items, list):
        raise ValueError(f"{path}: expected a list for verdicts")

    verdicts: list[Verdict] = []
    for index, item in enumerate(items, start=1):
        where = f"{path}: verdict {index}"
        if not isinstance(item, dict):
            raise ValueError(f"{where} is not a mapping")
        unknown = sorted(
            str(field)
            for field in item
            if field not in REQUIRED_FIELDS and field not in SCOPE_FIELDS
        )
        if unknown:
            raise ValueError(f"{where}: unknown fields {unknown}")
        for field in REQUIRED_FIELDS:
            if field == "date":
                continue
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{where}: no valid {field}")
        if item["term"] not in terms:
            raise ValueError(
                f"{where}: term {item['term']!r} is not in words.yaml"
            )
        if item["verdict"] not in VERDICTS:
            raise ValueError(f"{where}: invalid verdict {item['verdict']!r}")
        date = item.get("date")
        if isinstance(date, datetime.datetime):
            date = date.date()
        if isinstance(date, datetime.date):
            date = date.isoformat()
        if not isinstance(date, str):
            raise ValueError(f"{where}: invalid date")
        try:
            datetime.date.fromisoformat(date)
        except ValueError as error:
            raise ValueError(f"{where}: invalid date {date!r}") from error
        file = item.get("file")
        if file is not None and (not isinstance(file, str) or not file.strip()):
            raise ValueError(f"{where}: invalid file")
        line = item.get("line")
        if line is not None and (type(line) is not int or line < 1):
            raise ValueError(f"{where}: invalid line")
        context = item.get("context")
        if context is not None and (not isinstance(context, str) or not context.strip()):
            raise ValueError(f"{where}: invalid context")
        verdicts.append(
            Verdict(
                term=item["term"],
                verdict=item["verdict"],
                reason=item["reason"],
                source=item["source"],
                date=date,
                file=file,
                line=line,
                context=context,
            )
        )
    return verdicts


def matching_verdict(hit: dict, verdicts: list[Verdict]) -> Verdict | None:
    """Return the most specific verdict that applies to the hit.

    A verdict with more scope fields is more specific. Among equally specific
    verdicts, the later one in the file wins.
    """
    selected: Verdict | None = None
    for verdict in verdicts:
        if not verdict.matches(hit):
            continue
        if selected is None or verdict.specificity >= selected.specificity:
            selected = verdict
    return selected
