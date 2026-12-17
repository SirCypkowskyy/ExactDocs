"""Read Python source without importing it."""

import ast
from collections.abc import Set as AbstractSet
from pathlib import Path, PurePosixPath

from archcheck.constants import BUNDLED_WEB, EXCLUDED_PARTS, PACKAGES
from archcheck.source._module import Module


def parse(path: PurePosixPath, source: str) -> Module:
    """Parse one file for ``check``.

    Args:
        path: The path printed in violations; it also decides whether it is a constants module.
        source: The file's text.

    Returns:
        The parsed module.
    """
    return Module(path=path, source=source, tree=ast.parse(source, filename=str(path)))


def read_sources(
    packages: Path = PACKAGES, *, exclude: AbstractSet[str] = EXCLUDED_PARTS
) -> list[Module]:
    """Parse each workspace source once, with repository-relative paths for diagnostics.

    Args:
        packages: Directory containing the workspace packages.
        exclude: Directory names to ignore below the workspace root.

    Returns:
        Parsed modules in repository path order.
    """
    return [
        parse(
            PurePosixPath(file.relative_to(packages.parent).as_posix()),
            file.read_text(encoding="utf-8", newline=""),
        )
        for file in sorted(packages.glob("*/src/**/*.py"))
        if not file.is_relative_to(packages / BUNDLED_WEB)
        and exclude.isdisjoint(file.relative_to(packages).parts)
    ]


def by_name(modules: list[Module]) -> dict[str, Module]:
    """Index modules by the name they are imported under.

    Args:
        modules: All parsed files.

    Returns:
        Each module by its dotted name.

    Raises:
        ValueError: Two files claim one import path, such as ``a.py`` and ``a/__init__.py``.
    """
    files = {module.name: module for module in modules}
    if twice := sorted(str(module.path) for module in modules if files[module.name] is not module):
        message = f"{', '.join(twice)} share an import path with another file"
        raise ValueError(message)
    return files
