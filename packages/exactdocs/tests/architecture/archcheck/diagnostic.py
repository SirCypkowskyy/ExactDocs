"""Compiler-style diagnostics for architecture checks."""

from dataclasses import dataclass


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
