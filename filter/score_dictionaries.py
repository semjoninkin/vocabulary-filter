#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Stage 2: score words.yaml entries and filter hits with external dictionaries.

The dictionaries are downloaded at run time into a cache directory, verified
against the SHA-256 checksums in filter/lexicons.yaml, and never stored in the
repository. The command writes dictionary_scores.json and summary.json and, when
GITHUB_STEP_SUMMARY is set, appends Markdown tables. Scores never change the
exit status. Exit status 1 means a dictionary could not be downloaded or failed
its checksum, or an input file is invalid.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import yaml

FILTER_DIR = Path(__file__).resolve().parent
REPO_ROOT = FILTER_DIR.parent
sys.path.insert(0, str(FILTER_DIR))

from lexer.lexicons import (  # noqa: E402
    Lexicon,
    LexiconError,
    ensure_download,
    load_manifest,
    parse_lexicon,
)
from lexer.matching import load_words  # noqa: E402
from lexer.scoring import (  # noqa: E402
    gold_hits,
    group_by_category,
    markdown_summary,
    repository_hits,
    score_entries,
    score_hits,
)

DEFAULT_MANIFEST = FILTER_DIR / "lexicons.yaml"
DEFAULT_CACHE = FILTER_DIR / ".cache" / "lexicons"
DEFAULT_GOLD = FILTER_DIR / "fixtures" / "gold" / "gold.yaml"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stage 2 dictionary scoring.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--words", type=Path, default=REPO_ROOT / "words.yaml")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--out-dir", type=Path, default=Path("dictionary-scores"))
    parser.add_argument(
        "--local",
        action="append",
        default=[],
        metavar="ID=PATH",
        help="Read a local lexicon file for ID instead of downloading (tests).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    local = dict(item.split("=", 1) for item in args.local)
    try:
        specs = load_manifest(args.manifest)
        entries = load_words(args.words)
        gold_items = yaml.safe_load(args.gold.read_text(encoding="utf-8"))
    except (LexiconError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    lexicons: dict[str, Lexicon] = {}
    lexicon_status: list[dict[str, Any]] = []
    failures: list[str] = []
    for spec in specs:
        info: dict[str, Any] = {
            "id": spec.id,
            "name": spec.name,
            "version": spec.version,
            "url": spec.url,
            "sha256": spec.sha256,
            "license": spec.license,
            "citation": spec.citation,
            "status": spec.status,
        }
        if spec.status == "unavailable":
            info["reason"] = spec.reason
            lexicon_status.append(info)
            print(f"{spec.id}: unavailable ({spec.reason})")
            continue
        try:
            path = Path(local[spec.id]) if spec.id in local else ensure_download(spec, args.cache_dir)
            lexicon = parse_lexicon(spec, path)
        except (LexiconError, OSError, KeyError, ValueError) as error:
            failures.append(f"{spec.id}: {error}")
            info["status"] = "error"
            info["reason"] = str(error)
            lexicon_status.append(info)
            print(f"Error: {spec.id}: {error}", file=sys.stderr)
            continue
        lexicons[spec.id] = lexicon
        info["entries"] = len(lexicon.entries)
        info["source"] = "local" if spec.id in local else "download"
        lexicon_status.append(info)
        print(f"{spec.id}: ok, {len(lexicon.entries)} entries")

    if failures:
        print(
            "Dictionary download or integrity check failed: " + "; ".join(failures),
            file=sys.stderr,
        )
        return 1

    scored_entries = score_entries(entries, lexicons)
    hits, texts = repository_hits(args.repo_root, entries)
    scored_repo = score_hits(hits, texts, lexicons)
    scored_gold, gold_summary = gold_hits(gold_items, entries, lexicons)

    summary = {
        "stage": 2,
        "lexicons": lexicon_status,
        "entries": group_by_category(scored_entries, lexicons, active_only=True),
        "entries_including_cleared": group_by_category(scored_entries, lexicons, active_only=False),
        "repository_hits": group_by_category(scored_repo, lexicons, active_only=False),
        "gold": gold_summary,
    }
    scores = {
        "stage": 2,
        "lexicons": lexicon_status,
        "entries": scored_entries,
        "repository_hits": scored_repo,
        "gold_hits": scored_gold,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in (("dictionary_scores.json", scores), ("summary.json", summary)):
        (args.out_dir / name).write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    markdown = markdown_summary(summary)
    print(markdown)
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as stream:
            stream.write(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
