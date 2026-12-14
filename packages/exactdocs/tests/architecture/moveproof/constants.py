"""Names, paths and finding kinds of the move proof."""

from pathlib import Path
from typing import Final

SOURCE_TREES: Final[str] = "packages/*/src/**"
"""Glob of everything below the source roots, where a symbolic link would hide a module."""
SOURCES: Final[str] = f"{SOURCE_TREES}/*.py"
"""Glob of the production Python the proof covers, matched against repository paths."""
VERDICT: Final[Path] = Path("reports/move-proof.json")
"""Machine-readable result of the last run."""
SYMLINK: Final[str] = "120000"
"""Git's file mode for a symbolic link, whose target the proof would not read."""
EXPORTS: Final[str] = "__all__"
"""Export list, compared as a set of names for each module."""
COMPUTED: Final[frozenset[str]] = frozenset({"*"})
"""Stands for an export list that is not one literal list of names."""
FUTURE: Final[str] = "__future__"
"""Module whose imports change how the statements below them compile."""
UNNAMED: Final[str] = "<statement>"
"""Printed for a module statement that binds no single name."""
MODULE_FILES: Final[frozenset[str]] = frozenset(
    {"__cached__", "__file__", "__loader__", "__path__", "__spec__"}
)
"""Names a module binds to where its file is, so they follow the file's path."""
MODULE_NAMES: Final[frozenset[str]] = MODULE_FILES | {"__doc__", "__name__", "__package__"}
"""Names every module binds to its own identity."""
COMPILER_SYMBOLS: Final[frozenset[str]] = frozenset({"__conditional_annotations__"})
"""Names the compiler adds to a symbol table that no source reads."""
NAMESPACE_BUILTINS: Final[frozenset[str]] = frozenset({"eval", "exec", "globals"})
"""Builtins that read or write the namespace of the module they are called in."""
BUILTIN: Final[str] = "builtin"
"""Origin of a name its module does not bind and the builtins provide."""
UNRESOLVED: Final[str] = "unresolved"
"""Origin the proof cannot follow, which is a discrepancy on either side."""
UNBOUND: Final[str] = "unbound"
"""Printed for a name a module no longer binds."""

MOVED: Final[str] = "moved"
"""The same statement, now in another module."""
CHANGED: Final[str] = "changed"
"""A statement of that name exists on both sides with a different syntax tree."""
VANISHED: Final[str] = "vanished"
"""A base statement or effect-only import with no counterpart at the head."""
APPEARED: Final[str] = "appeared"
"""A head statement with no counterpart at the base."""
DUPLICATED: Final[str] = "duplicated"
"""A head statement copying a base statement that already has its counterpart."""
REBOUND: Final[str] = "rebound"
"""A name that now comes from somewhere else, or from somewhere the proof cannot follow."""
REORDERED: Final[str] = "reordered"
"""A statement that runs in another order than the ones it shares both modules with."""
EXPORTED: Final[str] = "exports"
"""A module whose export list names other things than before, or cannot be read."""
