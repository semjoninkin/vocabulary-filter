# SPDX-License-Identifier: CC0-1.0
"""Stop list: Python keywords and standard library module names.

Input: the path of stoplist.yaml (repository root by default).
Output: a frozenset of names suppressed in code contexts, and a check
whether the identifier containing a hit is one of those names.
Depends only on the standard library and PyYAML.
"""

from __future__ import annotations

from pathlib import Path

DEFAULT_STOPLIST_PATH = Path(__file__).resolve().parent.parent.parent / "stoplist.yaml"


def load_stoplist(path: Path) -> frozenset[str]:
    """Load Python keywords and standard library module names from YAML."""
    import yaml

    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"keywords", "stdlib_modules"}:
        raise ValueError(
            f"{path}: expected a mapping with keywords and stdlib_modules"
        )
    names: set[str] = set()
    for section in ("keywords", "stdlib_modules"):
        values = data[section]
        if not isinstance(values, list) or not all(
            isinstance(value, str) and value for value in values
        ):
            raise ValueError(f"{path}: expected a list of non-empty strings for {section}")
        names.update(values)
    return frozenset(names)


def is_identifier_char(char: str) -> bool:
    """Return whether a character can be part of a Python identifier."""
    return char.isalnum() or char == "_"


def is_stoplisted(text: str, start: int, end: int, stoplist: frozenset[str]) -> bool:
    """Return whether the identifier containing text[start:end] is in the stop list.

    The comparison is case-sensitive, because Python names are case-sensitive.
    """
    while start > 0 and is_identifier_char(text[start - 1]):
        start -= 1
    while end < len(text) and is_identifier_char(text[end]):
        end += 1
    return text[start:end] in stoplist
