"""Running statements on a connection: one row, one transaction, the versions a table holds."""

from collections.abc import Callable

import duckdb

from exactdocs.retrieval.constants._embedded._duckdb import (
    _DUCKDB_FTS_BUILD,
    _DUCKDB_HELD,
    _DUCKDB_MARK_FRESH,
    _DUCKDB_STATE_READ,
)
from exactdocs.retrieval.models import (
    HeldVersion,
)

type Connection = duckdb.DuckDBPyConnection


def held_rows(connection: Connection, table: str, library: str | None) -> list[HeldVersion]:
    """List the versions a table holds.

    Args:
        connection: The connection.
        table: The table.
        library: Only this library's, if given.

    Returns:
        One per version, by manifest ID.
    """
    if library is None:
        rows = connection.execute(_DUCKDB_HELD.format(table=table, where="")).fetchall()
    else:
        sql = _DUCKDB_HELD.format(table=table, where="WHERE library = $library")
        rows = connection.execute(sql, {"library": library}).fetchall()
    return [HeldVersion(manifest_id=m, library=lib, entries=int(n)) for m, lib, n in rows]


def one_row(connection: Connection, sql: str, params: object = None) -> tuple:
    """Run a query that returns one row.

    Args:
        connection: The connection.
        sql: The query.
        params: Its parameters.

    Returns:
        The row.

    Raises:
        duckdb.InternalException: It returned no row.
    """
    row = connection.execute(sql, params).fetchone()
    if row is None:
        message = f"no row from {sql!r}"
        raise duckdb.InternalException(message)
    return row


def in_transaction(connection: Connection, work: Callable[[], None]) -> None:
    """Run statements in one transaction, rolled back if one fails.

    Args:
        connection: The connection.
        work: The statements.
    """
    connection.begin()
    try:
        work()
    except BaseException:
        connection.rollback()
        raise
    connection.commit()


def refresh_fts(connection: Connection) -> None:
    """Rebuild the ``fts`` index if a write came after it (it never updates by itself).

    Args:
        connection: The connection.
    """
    (stale,) = one_row(connection, _DUCKDB_STATE_READ)
    if not stale:
        return

    def rebuild() -> None:
        """Index the whole table again, and record that it is current."""
        connection.execute(_DUCKDB_FTS_BUILD)
        connection.execute(_DUCKDB_MARK_FRESH)

    in_transaction(connection, rebuild)
