"""Read Python source without importing it."""

import ast
from collections.abc import Set as AbstractSet
from pathlib import Path, PurePosixPath

from archcheck.models import Module


def parse(path: PurePosixPath, source: str) -> Module:
    """Parse one file for ``check``.

    Args:
        path: The path printed in violations; it also decides whether it is a constants module.
        source: The file's text.

    Returns:
        The parsed module.
    """
    return Module(path=path, source=source, tree=ast.parse(source, filename=str(path)))


def read_sources(packages: Path, *, exclude: AbstractSet[str]) -> list[Module]:
    """Parse each workspace source once, with repository-relative paths for diagnostics."""
    return [
        parse(PurePosixPath(file.relative_to(packages.parent).as_posix()), file.read_text())
        for file in sorted(packages.glob("*/src/**/*.py"))
        if exclude.isdisjoint(file.relative_to(packages).parts)
    ]
