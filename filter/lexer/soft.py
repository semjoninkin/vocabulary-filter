# SPDX-License-Identifier: CC0-1.0
"""Discovery and decoding of files scanned in soft mode.

Input: the scan root and excluded directories.
Output: files whose types are not formally supported, and their decoded text.
Depends on the standard library, file_types, and paths.
"""

from __future__ import annotations

import os
from pathlib import Path

from .file_types import detect_file_type
from .paths import CACHE_DIRECTORIES, fallback_ignored, git_ignored_paths

SOFT_WARNING = (
    "File type is not formally supported; results are prone to errors "
    "and require manual review."
)


def find_soft_files(
    root: Path,
    excluded_directories: tuple[Path, ...] = (),
    excluded_file_paths: frozenset[Path] = frozenset(),
) -> list[Path]:
    """Return sorted files without a formally supported type."""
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

    found: list[Path] = []
    for current, directories, files in os.walk(root):
        directory = Path(current)
        directories[:] = [
            name
            for name in sorted(directories)
            if not ignored(directory / name, True)
        ]
        for name in files:
            path = directory / name
            if detect_file_type(name) is not None or ignored(path, False):
                continue
            if path.resolve() in excluded_file_paths:
                continue
            # Do not follow file links out of the scan root in soft mode.
            if path.is_symlink():
                continue
            if path.is_file():
                found.append(path)
    return sorted(found)


def read_soft_text(path: Path) -> str | None:
    """Return UTF-8 text, or None for a file containing NUL or invalid UTF-8."""
    data = Path(path).read_bytes()
    if bytes([0]) in data:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    # Match the universal newline translation of Path.read_text.
    return text.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
