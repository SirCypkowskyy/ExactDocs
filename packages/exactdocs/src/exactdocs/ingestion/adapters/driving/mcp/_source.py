"""``Source``: what an ``add_docs`` source names."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Source:
    """What an ``add_docs`` source names: a repository URL, a library ID, or a library name."""

    url: str | None = None
    """The ``https://`` URL to import from; ``None`` for an existing library."""
    library: str | None = None
    """The library ID: proposed by the URL, or given."""
    name: str | None = None
    """A library name to resolve to its ID."""
