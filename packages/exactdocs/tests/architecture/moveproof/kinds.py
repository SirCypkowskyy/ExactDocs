"""The closed set of things the move proof reports."""

from enum import StrEnum


class Kind(StrEnum):
    """What a finding says about a statement, a name or a module."""

    MOVED = "moved"
    """The same statement, now in another module."""
    CHANGED = "changed"
    """A statement of that name exists on both sides with a different syntax tree."""
    VANISHED = "vanished"
    """A base statement, effect-only import or module hook with no counterpart at the head."""
    APPEARED = "appeared"
    """A head statement, package or module hook with no counterpart at the base."""
    DUPLICATED = "duplicated"
    """A head statement copying a base statement that already has its counterpart."""
    REBOUND = "rebound"
    """A name that now comes from somewhere else, or from somewhere the proof cannot follow."""
    UNLOADED = "unloaded"
    """A moved statement that acts on import, in a module that nothing which loaded its old
    module imports."""
    REORDERED = "reordered"
    """A statement that runs in another order than the ones it shares both modules with."""
    LOADED = "loaded"
    """An import through which a module loads something it did not load before."""
    EXPORTED = "exports"
    """A module whose export list names other things than before, or cannot be read."""
