"""The source and syntax of one Python module."""

import ast
from dataclasses import dataclass
from pathlib import PurePosixPath

from archcheck.diagnostic import Violation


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

    def violation(self, line: int, *, rule: str, message: str) -> Violation:
        """Attach this module's repository path to a diagnostic.

        Args:
            line: The offending line.
            rule: The rule name.
            message: Guidance for the author.

        Returns:
            A diagnostic at this location.
        """
        return Violation(path=str(self.path), line=line, rule=rule, message=message)
