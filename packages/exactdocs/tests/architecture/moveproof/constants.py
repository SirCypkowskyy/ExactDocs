"""Names, paths and finding kinds of the move proof."""

from pathlib import Path
from typing import Final

SOURCES: Final[str] = ":(glob)packages/*/src/**/*.py"
"""Git pathspec of the production Python the proof covers."""
VERDICT: Final[Path] = Path("reports/move-proof.json")
"""Machine-readable result of the last run."""
EXPORTS: Final[str] = "__all__"
"""Export list, which a move has to rewrite in both modules."""
UNNAMED: Final[str] = "<statement>"
"""Printed for a module statement that binds no single name."""
MODULE_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {
        "__doc__",
        "__file__",
        "__name__",
        "__package__",
        "__path__",
        "__spec__",
    }
)
"""Names every module binds to its own identity, so their value follows the statement's module."""
UNBOUND: Final[str] = "builtin"
"""Printed as the origin of a name its module does not bind."""

MOVED: Final[str] = "moved"
"""The same statement, now in another module."""
CHANGED: Final[str] = "changed"
"""A statement of that name exists on both sides with a different syntax tree."""
VANISHED: Final[str] = "vanished"
"""A base statement with no counterpart at the head."""
APPEARED: Final[str] = "appeared"
"""A head statement with no counterpart at the base."""
DUPLICATED: Final[str] = "duplicated"
"""A head statement copying a base statement that already has its counterpart."""
REBOUND: Final[str] = "rebound"
"""An unchanged statement reading a module name that now comes from somewhere else."""
