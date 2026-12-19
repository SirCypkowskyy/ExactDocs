"""Stream bounded batches of application rows and vectors into PostgreSQL."""

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from itertools import starmap
from typing import Any, Literal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    column,
    func,
    select,
    table,
)
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.types import TypeEngine

from exactdocs.bootstrap.cli.move_to_postgres._records.error import MoveError
from exactdocs.bootstrap.cli.move_to_postgres._records.space import Space
from exactdocs.bootstrap.cli.move_to_postgres._target import first_line
from exactdocs.bootstrap.cli.move_to_postgres._values import as_bytes, convert, integer
from exactdocs.bootstrap.storage.constants import (
    MOVE_BATCH_BYTES,
    MOVE_BATCH_ROWS,
)
from exactdocs.retrieval.adapters.driven.postgres_vectors import PostgresVectorIndex
from exactdocs.retrieval.adapters.driven.sqlite_vectors import unpack
from exactdocs.retrieval.adapters.driven.vector_tables import vector_table


async def copy_table(
    connection: AsyncConnection, db: sqlite3.Connection, name: str, types: Mapping[str, str]
) -> int:
    """Copy one table's rows, a batch at a time, converting each value to its column's type.

    Args:
        connection: The PostgreSQL transaction.
        db: The SQLite snapshot.
        name: The table.
        types: Its columns and their PostgreSQL types.

    Returns:
        The rows copied.

    Raises:
        MoveError: A row cannot be read, or a value cannot be stored in its column.
    """
    names = list(types)
    insert = table(name, *(column(c, _column_type(types[c])) for c in names)).insert()
    listed = ", ".join(f'"{c}"' for c in names)
    query = f'SELECT {_rowid(db, name)}, {listed} FROM "{name}"'  # ruff: ignore[suspicious-sql-string-construction]
    copied = 0
    for batch in _read(db, name, query):
        values = [_converted(name, types, row) for row in batch]
        try:
            await connection.execute(insert, values)
        except DBAPIError as exc:
            message = f"Copying {name} into PostgreSQL failed: {first_line(exc)}. Nothing was kept."
            raise MoveError(message) from exc
        copied += len(values)
    return copied


def _rowid(db: sqlite3.Connection, name: str) -> Literal["rowid", "NULL"]:
    """Name what identifies a row in messages: its ``rowid``, none for ``WITHOUT ROWID``.

    Args:
        db: The SQLite snapshot.
        name: The table.

    Returns:
        ``rowid``, or ``NULL`` for a table without one.
    """
    try:
        db.execute(f'SELECT rowid FROM "{name}" LIMIT 0')  # ruff: ignore[suspicious-sql-string-construction]
    except sqlite3.OperationalError:  # no such column: a WITHOUT ROWID table
        return "NULL"
    return "rowid"


def _read(db: sqlite3.Connection, name: str, query: str) -> Iterator[list[tuple[object, ...]]]:
    """Read a SQLite table's rows in batches; a row SQLite cannot hand over stops the move.

    Args:
        db: The SQLite snapshot.
        name: The table, for the message.
        query: The ``SELECT`` that reads it.

    Yields:
        Each batch of rows.

    Raises:
        MoveError: SQLite cannot read a row (text that is not UTF-8, a damaged page...).
    """
    try:
        yield from _batches(db.execute(query))
    except sqlite3.Error as exc:
        message = (
            f"Cannot read {name} from the SQLite database: {exc}. Fix or delete that row in the "
            "SQLite database (with every process stopped), then move again. Nothing was kept."
        )
        raise MoveError(message) from exc


def _converted(name: str, types: Mapping[str, str], row: Sequence[object]) -> dict[str, object]:
    """Convert one SQLite row (its ``rowid`` first) to the values of its PostgreSQL columns.

    Args:
        name: The table, for the message.
        types: Its columns and their PostgreSQL types, in the row's order.
        row: The ``rowid`` (``None`` for a ``WITHOUT ROWID`` table), then a value per column.

    Returns:
        Column to value.

    Raises:
        MoveError: A value does not fit its column; the message names the table, the column and
            the row.
    """
    rowid, *values = row
    where = "a row" if rowid is None else f"the row with rowid {rowid}"
    converted: dict[str, object] = {}
    for (column_name, data_type), value in zip(types.items(), values, strict=True):
        try:
            converted[column_name] = convert(value, data_type)
        except ValueError as exc:
            message = f"{name}.{column_name} of {where} cannot be copied: {exc}. Nothing was kept."
            raise MoveError(message) from exc
    return converted


def _column_type(data_type: str) -> TypeEngine[Any]:
    """Return SQLAlchemy's type for a PostgreSQL column type, for an insert's bound values.

    Args:
        data_type: One of ``MOVE_COLUMN_TYPES``.

    Returns:
        The type.
    """
    types: dict[str, type[TypeEngine[Any]]] = {
        "bigint": BigInteger,
        "boolean": Boolean,
        "bytea": LargeBinary,
        "character varying": String,
        "integer": Integer,
        "smallint": SmallInteger,
    }
    return types.get(data_type, Text)()


def _batches(rows: Iterator[tuple[object, ...]]) -> Iterator[list[tuple[object, ...]]]:
    """Group rows into batches of at most ``MOVE_BATCH_ROWS`` rows and about ``MOVE_BATCH_BYTES``.

    Args:
        rows: The rows, as SQLite returns them.

    Yields:
        Each batch.
    """
    batch: list[tuple[object, ...]] = []
    size = 0
    for row in rows:
        batch.append(row)
        size += sum(len(v) for v in row if isinstance(v, str | bytes))
        if len(batch) >= MOVE_BATCH_ROWS or size >= MOVE_BATCH_BYTES:
            yield batch
            batch, size = [], 0
    if batch:
        yield batch


async def copy_vectors(
    connection: AsyncConnection, db: sqlite3.Connection, vectors: PostgresVectorIndex, space: Space
) -> None:
    """Create a live space's pgvector table and copy its vectors (float32, exactly).

    Args:
        connection: The PostgreSQL transaction; the space's row is already copied.
        db: The SQLite snapshot.
        vectors: The PostgreSQL vector store.
        space: The space.

    Raises:
        MoveError: A stored vector is damaged, or the table holds another count afterwards.
    """
    await vectors.create_table(connection, space.id, space.dimensions)
    name = vector_table(space.id)
    query = f'SELECT chunk_key, embedding FROM "{name}"'  # ruff: ignore[suspicious-sql-string-construction]
    for batch in _read(db, name, query):
        try:
            rows = list(starmap(_vector_row, batch))
        except ValueError as exc:
            message = f"A vector of {name} cannot be copied: {exc}."
            raise MoveError(message) from exc
        await vectors.insert_rows(connection, space.id, rows)
    copied = await connection.scalar(select(func.count()).select_from(table(name)))
    if copied != space.vectors:
        message = f"{name} holds {copied} vectors after the copy, not {space.vectors}."
        raise MoveError(message)


def _vector_row(key: object, blob: object) -> tuple[int, tuple[float, ...]]:
    """Read one row of a SQLite vector table.

    Args:
        key: The chunk's row ID.
        blob: Its vector, float32 values.

    Returns:
        The row ID and the vector.

    Raises:
        ValueError: The row is not an ID and a whole number of float32 values.
    """
    chunk, stored = integer(key), as_bytes(blob)
    if chunk is None or stored is None:
        message = f"chunk {key!r} has no stored vector"
        raise ValueError(message)
    return chunk, unpack(stored)
