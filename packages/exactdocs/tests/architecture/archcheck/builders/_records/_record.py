"""A first-party class a builder may read fields of."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Record:
    """A first-party class, by the module that defines it and its qualified name."""

    module: str
    """The module that defines the class."""
    name: str
    """Qualified name inside the module, ``Outer.Inner`` for a nested class."""
