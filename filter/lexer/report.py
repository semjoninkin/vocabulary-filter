# SPDX-License-Identifier: CC0-1.0
"""Report: file discovery, the review baseline, and the JSON report.

Input: the scan root, compiled dictionary entries, review decisions, the
stop list, and whether Python files are included.
Output: the stage 1 report dictionary, which the command-line entry point
writes as JSON. Depends on tokenization and matching.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .file_types import CONFIG_TYPES, detect_file_type
from .matching import WordEntry, match_path_components, match_text
from .paths import find_path_components
from .rules import DEFAULT_RULES_PATH, load_rules
from .soft import SOFT_WARNING, find_soft_files, read_soft_text
from .stoplist import DEFAULT_STOPLIST_PATH, load_stoplist
from .tokenization import CODE_SUFFIX, CONTEXTS

REVIEW_NOTE = (
    "README.md describes technical senses in the keep field and assigns the "
    "distinction between technical and other senses to review, but it defines "
    "no automatic rule for that distinction. Matches for entries with a keep "
    "field are therefore marked needs_review."
)
WORD_FORMS_NOTE = (
    "Word forms are matched exactly as listed in words.yaml or through its "
    "patterns (match_type exact), through spaCy lemmas (match_type lemma), or "
    "through NLTK Snowball stems (match_type stem). Precedence is exact > lemma "
    "> stem. A match found only through a stem is always needs_review."
)
PIPELINE = (
    "tokenization",
    "stemming",
    "spacy_lemmatization",
    "matching",
    "report",
)
MATCH_TYPES = ("exact", "lemma", "stem")
STATUSES = ("flagged", "needs_review", "reviewed")
DEFAULT_REVIEWS_PATH = Path(__file__).resolve().parent.parent / "reviews.yaml"
# Data inside the filter directory that contains flagged words by design. The
# opt-in self-scan (--include-filter) leaves these out: the fixtures, the CI
# baselines, and the review baseline, which records terms of reviewed hits.
SELF_SCAN_EXCLUDED_DIRECTORIES = ("fixtures", "ci_baselines")
SELF_SCAN_EXCLUDED_FILES = ("reviews.yaml",)


def tool_directory() -> Path:
    """Return the filter directory, which the default scan excludes."""
    return Path(__file__).resolve().parent.parent


def excluded_directories(include_filter: bool = False) -> tuple[Path, ...]:
    """Return the directories that discovery skips.

    By default the whole filter directory is skipped. With include_filter, the
    filter directory is scanned, except its data directories.
    """
    filter_dir = tool_directory()
    if not include_filter:
        return (filter_dir,)
    return tuple(filter_dir / name for name in SELF_SCAN_EXCLUDED_DIRECTORIES)


def excluded_files(include_filter: bool = False) -> frozenset[Path]:
    """Return the files that discovery skips; only the self-scan skips files."""
    if not include_filter:
        return frozenset()
    filter_dir = tool_directory()
    return frozenset((filter_dir / name).resolve() for name in SELF_SCAN_EXCLUDED_FILES)


def find_markdown_files(root: Path, include_filter: bool = False) -> list[Path]:
    """Return sorted Markdown files under root, excluding .git and this filter.

    The directory containing this script is excluded, including its fixtures.
    When the fixtures directory itself is the root, its Markdown files are
    discovered. With include_filter, the filter directory is scanned, except
    the self-scan data exclusions.
    """
    root = Path(root)
    excluded = {directory.resolve() for directory in excluded_directories(include_filter)}
    excluded_file_paths = excluded_files(include_filter)
    found: list[Path] = []
    for current, directories, files in os.walk(root):
        directory = Path(current)
        directories[:] = [
            name
            for name in directories
            if name != ".git" and (directory / name).resolve() not in excluded
        ]
        for name in files:
            path = directory / name
            if path.resolve() in excluded_file_paths:
                continue
            if name.endswith(".md") and path.is_file():
                found.append(path)
    return sorted(found)


def find_scan_files(
    root: Path,
    include_code: bool = False,
    include_config: bool = False,
    include_soft: bool = False,
    include_filter: bool = False,
) -> list[Path]:
    """Return sorted files to scan: Markdown, plus optional file types.

    The exclusions are the same as for find_markdown_files.
    """
    root = Path(root)
    found = find_markdown_files(root, include_filter)
    skipped = excluded_directories(include_filter)
    excluded = {directory.resolve() for directory in skipped}
    excluded_file_paths = excluded_files(include_filter)
    if not include_code and not include_config:
        if include_soft:
            return sorted(
                found + find_soft_files(root, skipped, excluded_file_paths)
            )
        return found
    for current, directories, files in os.walk(root):
        directory = Path(current)
        directories[:] = [
            name
            for name in directories
            if name != ".git" and (directory / name).resolve() not in excluded
        ]
        for name in files:
            path = directory / name
            if path.resolve() in excluded_file_paths:
                continue
            file_type = detect_file_type(name)
            if path.is_file() and (
                (include_code and file_type == "python")
                or (include_config and file_type in CONFIG_TYPES)
            ):
                found.append(path)
    if include_soft:
        found.extend(find_soft_files(root, skipped, excluded_file_paths))
    return sorted(found)


@dataclass(frozen=True)
class Review:
    """A recorded review decision for a needs_review hit."""

    term: str
    file: str
    matched: str
    decision: str
    note: str | None


def load_reviews(path: Path) -> list[Review]:
    """Load review decisions from a reviews.yaml file; a missing file is empty."""
    import yaml

    path = Path(path)
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a list of review decisions")
    reviews: list[Review] = []
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"{path}: review {index} is not a mapping")
        term, file, matched = item.get("term"), item.get("file"), item.get("matched")
        decision, note = item.get("decision"), item.get("note")
        if not all(isinstance(v, str) and v for v in (term, file, matched)):
            raise ValueError(f"{path}: review {index} needs term, file, and matched")
        if decision not in ("keep", "replace"):
            raise ValueError(f"{path}: review {index} has invalid decision {decision!r}")
        if note is not None and not isinstance(note, str):
            raise ValueError(f"{path}: review {index} has a non-text note")
        reviews.append(Review(term, file, matched, decision, note))
    return reviews


def route_all_to_review(hits: list[dict[str, Any]]) -> None:
    """Temporary manual-review routing: every flagged hit becomes needs_review.

    Until statistics and models are added, no hit stays flagged, Markdown text
    included: Python code, configuration files (YAML, shell, Dockerfile), file
    and directory names (context path), and soft-mode files of unsupported
    types are routed the same way. Hits that are already needs_review keep
    that status. Recorded reviews are applied afterwards, so they can still
    turn a routed hit into reviewed. The status value flagged stays in the
    schema for future stages.
    """
    for hit in hits:
        if hit["status"] == "flagged":
            hit["status"] = "needs_review"


def apply_reviews(hits: list[dict[str, Any]], reviews: list[Review]) -> None:
    """Mark needs_review hits with a recorded decision as reviewed."""
    index = {(r.term, r.file, r.matched): r for r in reviews}
    for hit in hits:
        hit["decision"] = None
        hit["review_note"] = None
        review = index.get((hit["term"], hit["file"], hit["matched"]))
        if review is not None and hit["status"] == "needs_review":
            hit["status"] = "reviewed"
            hit["decision"] = review.decision
            hit["review_note"] = review.note


def without_soft_output(files: list[Path], output: Path) -> list[Path]:
    """Exclude the output report written by the command from soft scanning."""
    output_path = Path(output).resolve()
    return [
        path
        for path in files
        if not (detect_file_type(path) is None and path.resolve() == output_path)
    ]


def build_words_report(
    root: Path,
    entries: list[WordEntry],
    reviews: list[Review] | None = None,
    include_code: bool = False,
    stoplist: frozenset[str] | None = None,
    include_config: bool = False,
    include_soft: bool = False,
    soft_output: Path | None = None,
    rules_path: Path | None = None,
    include_filter: bool = False,
) -> dict[str, Any]:
    """Match all discovered files and return a stage 1 report."""
    root = Path(root)
    if stoplist is None:
        stoplist = load_stoplist(DEFAULT_STOPLIST_PATH)
    reviews = reviews or []
    rules = load_rules(
        DEFAULT_RULES_PATH if rules_path is None else rules_path,
        {entry.word for entry in entries},
    )
    files = find_scan_files(
        root,
        include_code,
        include_config=include_config,
        include_soft=include_soft,
        include_filter=include_filter,
    )
    if include_soft and soft_output is not None:
        files = without_soft_output(files, soft_output)
    hits: list[dict[str, Any]] = []
    file_counts: dict[str, int] = {}
    skipped_binary_files = 0
    for path in files:
        relative = path.relative_to(root).as_posix()
        file_type = detect_file_type(path)
        soft = include_soft and file_type is None
        if soft:
            text = read_soft_text(path)
            if text is None:
                skipped_binary_files += 1
                continue
        else:
            text = path.read_text(encoding="utf-8")
        file_hits = match_text(
            text,
            entries,
            relative,
            code_file=path.suffix == CODE_SUFFIX,
            stoplist=stoplist,
            config_file=file_type in CONFIG_TYPES,
        )
        for hit in file_hits:
            if soft:
                hit["file_type"] = "other"
                hit["mode"] = "soft"
                hit["warning"] = SOFT_WARNING
            else:
                hit["file_type"] = file_type
        file_counts[relative] = len(file_hits)
        hits.extend(file_hits)
    components = find_path_components(
        root,
        excluded_directories(include_filter),
        excluded_files(include_filter),
    )
    path_hits = match_path_components(components, entries)
    for hit in path_hits:
        hit["file_type"] = (
            "directory"
            if hit["path_type"] == "directory"
            else detect_file_type(hit["file"]) or "other"
        )
    hits.extend(path_hits)
    route_all_to_review(hits)
    apply_reviews(hits, reviews)
    report: dict[str, Any] = {
        "pipeline": list(PIPELINE),
        "stage": 1,
        "mode": "words",
        "markdown_files": sum(1 for path in files if path.suffix == ".md"),
        "python_files": sum(1 for path in files if path.suffix == CODE_SUFFIX),
        "include_code": include_code,
        "files": file_counts,
        "hit_count": len(hits),
        "counts_by_status": {
            status: sum(1 for hit in hits if hit["status"] == status)
            for status in STATUSES
        },
        "counts_by_match_type": {
            match_type: sum(1 for hit in hits if hit["match_type"] == match_type)
            for match_type in MATCH_TYPES
        },
        "notes": [REVIEW_NOTE, WORD_FORMS_NOTE],
        "counts_by_context": {
            context: sum(1 for hit in hits if hit["context"] == context)
            for context in CONTEXTS
        },
        "hits": hits,
    }
    if include_soft:
        report["skipped_binary_files"] = skipped_binary_files
    return report
