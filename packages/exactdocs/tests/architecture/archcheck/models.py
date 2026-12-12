"""Parsed modules and diagnostics."""

import ast
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TypedDict


@dataclass(frozen=True, slots=True, kw_only=True)
class Violation:
    """One broken rule at one place."""

    path: str
    """File, as given to the checker."""
    line: int
    """1-based line of the offending definition."""
    rule: str
    """Rule name, as listed in test_conventions.py."""
    message: str
    """What is wrong and how to fix it."""

    def __str__(self) -> str:
        """Render as ``path:line: rule: message``.

        Returns:
            The violation on one line, the way compilers and linters print them.
        """
        return f"{self.path}:{self.line}: {self.rule}: {self.message}"


class Location(TypedDict):
    """Where a violation is, as keyword arguments of ``Violation``."""

    path: str
    """File, as given to the checker."""
    line: int
    """1-based line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Module:
    """A parsed source file."""

    path: PurePosixPath
    """Path printed in violations."""
    source: str
    """The file's text."""
    tree: ast.Module
    """The parsed file."""

    @property
    def name(self) -> str:
        """Dotted import name below src, with __init__.py naming its package."""
        parts = list(self.path.with_suffix("").parts)
        if "src" in parts:
            parts = parts[parts.index("src") + 1 :]
        if parts[-1] == "__init__":
            parts.pop()
        return ".".join(parts)
