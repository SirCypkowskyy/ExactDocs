"""An entity whose text is a file."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class EntityFile:
    """An entity declared as a file: ``<!ENTITY ddl SYSTEM "ddl.sgml">``."""

    named: str
    """The file as the declaration writes it."""
    path: str | None
    """Its repository path, or None when it is not one (a URL, a path out of the repository)."""
