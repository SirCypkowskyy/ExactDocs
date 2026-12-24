"""Reading the rows of a ``libsql`` cursor."""

from collections.abc import Sequence

from exactdocs.retrieval.adapters.driven.libsql_index._engines._cursor import Cursor
from exactdocs.retrieval.adapters.driven.libsql_index._engines._protocol import Row


def fetched(cursor: Cursor, sql: str, args: Sequence[object]) -> list[Row]:
    """Run one statement on a ``libsql`` cursor and return its rows.

    Args:
        cursor: The cursor.
        sql: The statement.
        args: Its positional arguments.

    Returns:
        The rows, as tuples.
    """
    return [tuple(row) for row in cursor.execute(sql, tuple(args)).fetchall() or ()]
