"""The tables: the search table and its state, and one table per embedding space."""

import re

from exactdocs.retrieval.adapters.driven.duckdb_index._queries import Connection
from exactdocs.retrieval.constants._embedded._duckdb import (
    _DUCKDB_FTS_BUILT,
    _DUCKDB_MARK_STALE,
    _DUCKDB_SEARCH_CREATE,
    _DUCKDB_STATE_FIRST,
    _DUCKDB_STATE_READ,
    _DUCKDB_VECTOR_TABLES,
    DUCKDB_FTS_SCHEMA,
    DUCKDB_VECTOR_TABLE_PREFIX,
)
from exactdocs.retrieval.models import (
    EmbeddingSpaceId,
)

_space_table = re.compile(rf"{DUCKDB_VECTOR_TABLE_PREFIX}\d+")


def space_table_of(space_id: EmbeddingSpaceId) -> str:
    """Name a space's table.

    Args:
        space_id: The space.

    Returns:
        ``exactdocs_vectors_<id>``.
    """
    return f"{DUCKDB_VECTOR_TABLE_PREFIX}{int(space_id)}"


def prepare_search(connection: Connection) -> None:
    """Create the search tables it lacks; a missing ``fts`` index counts as stale.

    Args:
        connection: The connection.
    """
    for statement in _DUCKDB_SEARCH_CREATE:
        connection.execute(statement)
    if connection.execute(_DUCKDB_STATE_READ).fetchone() is None:
        connection.execute(_DUCKDB_STATE_FIRST)
    if connection.execute(_DUCKDB_FTS_BUILT, {"schema": DUCKDB_FTS_SCHEMA}).fetchone() is None:
        connection.execute(_DUCKDB_MARK_STALE)


def space_tables(connection: Connection) -> list[str]:
    """List the spaces' tables.

    Args:
        connection: The connection.

    Returns:
        Their names.
    """
    rows = connection.execute(_DUCKDB_VECTOR_TABLES, {"prefix": DUCKDB_VECTOR_TABLE_PREFIX})
    return [name for (name,) in rows.fetchall() if _space_table.fullmatch(name)]


def no_tables(_: Connection) -> None:
    """Prepare nothing: a space's table is made at its first put.

    Args:
        _: The connection.
    """
