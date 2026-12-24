"""The ``[index_backends.libsql]`` options, once checked."""

from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.libsql_index._engines import Engine


@dataclass(frozen=True, slots=True, kw_only=True)
class LibsqlOptions:
    """The ``[index_backends.libsql]`` options, checked."""

    engine: Engine
    """How to reach libSQL."""
    prefix: str
    """What every table name starts with."""
    compress_neighbors: str
    """How the vector index stores a neighbour's vector."""
    max_neighbors: int | None
    """The most neighbours of a node in the vector index."""
