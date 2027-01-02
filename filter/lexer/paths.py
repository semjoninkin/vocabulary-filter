# SPDX-License-Identifier: CC0-1.0
"""Discovery and splitting of directory and file names.

Input: the scan root and excluded directories.
Output: relative path components with positions. Each directory and file
appears under a single relative name; the scan root is not included.
Contents are not read. Depends only on the standard library and Git, when
the scan root is inside a Git working tree.
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

CACHE_DIRECTORIES = frozenset({"__pycache__", ".cache", ".pytest_cache"})


@dataclass(frozen=True)
class PathComponent:
    """A word taken from one file or directory name."""

    path: str
    name: str
    path_type: str
    component_index: int
    text: str
    start: int
    end: int


def split_path_name(name: str) -> list[tuple[str, int, int]]:
    """Split a name on slashes, hyphens, underscores, dots, and digits."""
    line_breaks = "".join(
        chr(code)
        for code in (10, 11, 12, 13, 28, 29, 30, 133, 8232, 8233)
    )
    result: list[tuple[str, int, int]] = []
    start = 0
    for index, char in enumerate(name):
        if char in "/_.-" or char.isdecimal() or char in line_breaks:
            if index > start:
                result.append((name[start:index], start, index))
            start = index + 1
    if start < len(name):
        result.append((name[start:], start, len(name)))
    return result


def git_ignored_paths(root: Path) -> set[str] | None:
    """Return untracked ignored paths in a Git working tree, or None outside Git."""
    try:
        completed = subprocess.run(
            [
                "git",
                "-c",
                "core.excludesFile=/dev/null",
                "-C",
                str(root),
                "ls-files",
                "--others",
                "--ignored",
                "--exclude-standard",
                "--directory",
                "-z",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except FileNotFoundError:
        return None
    if completed.returncode != 0:
        return None
    return {
        os.fsdecode(item).rstrip("/")
        for item in completed.stdout.split(b"\0")
        if item
    }


def fallback_ignored(root: Path, path: Path, is_dir: bool) -> bool:
    """Apply local .gitignore files when the scan root is not in a Git tree."""
    ignored = False
    parents = [root]
    relative_parent = path.parent.relative_to(root)
    for part in relative_parent.parts:
        parents.append(parents[-1] / part)
    for parent in parents:
        ignore_file = parent / ".gitignore"
        if not ignore_file.is_file():
            continue
        relative = path.relative_to(parent).as_posix()
        for raw in ignore_file.read_text(encoding="utf-8").splitlines():
            pattern = raw.strip()
            if not pattern or pattern.startswith("#"):
                continue
            negate = pattern.startswith("!")
            if negate:
                pattern = pattern[1:]
            directory_only = pattern.endswith("/")
            pattern = pattern.rstrip("/")
            if not pattern or (directory_only and not is_dir):
                continue
            anchored = pattern.startswith("/") or "/" in pattern
            pattern = pattern.lstrip("/")
            candidate = relative if anchored else path.name
            if fnmatch.fnmatchcase(candidate, pattern):
                ignored = not negate
    return ignored


def find_path_components(
    root: Path,
    excluded_directories: tuple[Path, ...] = (),
    excluded_file_paths: frozenset[Path] = frozenset(),
) -> list[PathComponent]:
    """Discover file and directory names and split each name into words."""
    root = Path(root)
    excluded = {Path(directory).resolve() for directory in excluded_directories}
    ignored_paths = git_ignored_paths(root)

    def ignored(path: Path, is_dir: bool) -> bool:
        if path.name == ".git":
            return True
        if is_dir and (
            path.name in CACHE_DIRECTORIES or path.resolve() in excluded
        ):
            return True
        if ignored_paths is not None:
            return path.relative_to(root).as_posix() in ignored_paths
        return fallback_ignored(root, path, is_dir)

    found: list[tuple[Path, str]] = []
    for current, directories, files in os.walk(root):
        directory = Path(current)
        directories[:] = [
            name
            for name in sorted(directories)
            if not ignored(directory / name, True)
        ]
        for name in directories:
            found.append((directory / name, "directory"))
        for name in sorted(files):
            path = directory / name
            if not ignored(path, False) and path.resolve() not in excluded_file_paths:
                found.append((path, "file"))

    components: list[PathComponent] = []
    for path, path_type in sorted(found, key=lambda item: item[0].relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        for token, start, end in split_path_name(path.name):
            components.append(
                PathComponent(
                    path=relative,
                    name=path.name,
                    path_type=path_type,
                    component_index=len(path.relative_to(root).parts) - 1,
                    text=token,
                    start=start,
                    end=end,
                )
            )
    return components
