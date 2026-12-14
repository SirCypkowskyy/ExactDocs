"""Package width, module families and the words a module name may not end in."""

from typing import Final

MAX_MODULES: Final[int] = 9
"""Python modules allowed side by side in one package directory, not counting ``__init__.py``."""
MAX_FAMILY: Final[int] = 2
"""Sibling modules that may share a name prefix before they belong in a subpackage of that name."""
FAMILY_EXEMPT: Final[frozenset[str]] = frozenset(
    {"no", "get", "list", "check", "save", "delete", "set", "find", "make", "build"}
)
"""First words that are a verb or a negation: one use case each, and none names a package."""
FILLER_WORDS: Final[tuple[str, ...]] = (
    "wiring",
    "utils",
    "util",
    "helpers",
    "helper",
    "misc",
    "common",
    "stuff",
    "impl",
)
"""Last words of a module name that say nothing about what it holds."""
