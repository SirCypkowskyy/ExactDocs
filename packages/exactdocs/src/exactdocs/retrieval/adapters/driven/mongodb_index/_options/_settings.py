"""The checked options of both backends."""

from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.mongodb_index._connection import Connect


@dataclass(frozen=True, slots=True, kw_only=True)
class MongoSettings:
    """The options, checked: what both factories build from."""

    connect: Connect
    """Makes a client of the configured server."""
    database: str
    """The ``database`` option."""
    collection: str
    """The ``collection`` option."""
    index_timeout: int
    """The ``index_timeout`` option, in seconds."""
    hidden: tuple[str, ...] = field(repr=False)
    """The secrets no message repeats; never in the ``repr``."""
    hybrid: bool
    """The ``hybrid`` option."""
    exact: bool
    """``vector_search = "exact"``."""
