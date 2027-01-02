#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Check that the lexer package has no circular imports.

The imports of every module in filter/lexer/ are read from the syntax tree,
without importing the modules. The script exits with status 1 if a module of
the package imports another module of the package in a cycle, or imports the
command-line entry point lexicon_filter.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent / "lexer"
PACKAGE = "lexer"


def module_name(path: Path) -> str:
    if path.name == "__init__.py":
        return PACKAGE
    return f"{PACKAGE}.{path.stem}"


def imported_modules(path: Path, name: str, known: set[str]) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - (node.level - 1)]
                prefix = ".".join(base + ([node.module] if node.module else []))
            else:
                prefix = node.module or ""
            found.add(prefix)
            for alias in node.names:
                found.add(f"{prefix}.{alias.name}")
    return {item for item in found if item in known}


def find_cycle(graph: dict[str, set[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for neighbor in sorted(graph[node]):
            if state.get(neighbor) == 1:
                return stack[stack.index(neighbor):] + [neighbor]
            if state.get(neighbor, 0) == 0:
                cycle = visit(neighbor)
                if cycle:
                    return cycle
        stack.pop()
        state[node] = 2
        return None

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            cycle = visit(node)
            if cycle:
                return cycle
    return None


def main() -> int:
    paths = sorted(PACKAGE_DIR.glob("*.py"))
    names = {module_name(path): path for path in paths}
    known = set(names)
    graph = {
        name: imported_modules(path, name, known) for name, path in names.items()
    }

    problems: list[str] = []
    for name, path in names.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(
                alias.name == "lexicon_filter" for alias in node.names
            ):
                problems.append(f"{name} imports lexicon_filter")
            if isinstance(node, ast.ImportFrom) and node.module == "lexicon_filter":
                problems.append(f"{name} imports lexicon_filter")

    for name in sorted(graph):
        imports = ", ".join(sorted(graph[name])) or "(none)"
        print(f"{name} -> {imports}")

    cycle = find_cycle(graph)
    if cycle:
        problems.append("import cycle: " + " -> ".join(cycle))

    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    print(f"No import cycles in {PACKAGE}: {len(graph)} modules checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
