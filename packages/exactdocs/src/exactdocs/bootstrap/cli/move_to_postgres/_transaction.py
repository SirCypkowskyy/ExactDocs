"""Migrate and copy under the advisory lock, verifying counts before commit."""

import sqlite3
from collections.abc import Sequence

from sqlalchemy import (
    func,
    select,
    table,
    text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.bootstrap.cli.move_to_postgres._records.error import MoveError
from exactdocs.bootstrap.cli.move_to_postgres._records.space import Space
from exactdocs.bootstrap.cli.move_to_postgres._rows import copy_table, copy_vectors
from exactdocs.bootstrap.cli.move_to_postgres._schema import (
    compare_schemas,
    copy_order,
    references,
    target_columns,
)
from exactdocs.bootstrap.cli.move_to_postgres._target import (
    first_line,
    refuse_unless_empty_in,
    set_sequences,
)
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.constants import (
    MIGRATION_LOCK,
    MIGRATIONS,
)
from exactdocs.bootstrap.storage.database import shown_url
from exactdocs.bootstrap.storage.revisions import upgrade_postgres
from exactdocs.retrieval.adapters.driven.postgres_vectors import PostgresVectorIndex
from exactdocs.retrieval.models import SpaceState


async def copy_into(
    engine: AsyncEngine,
    db: sqlite3.Connection,
    spaces: Sequence[Space],
    dbos_schema: str,
    *,
    with_vectors: bool,
) -> dict[str, int]:
    """Run the copy in one PostgreSQL transaction; any failure rolls all of it back.

    Args:
        engine: The PostgreSQL database.
        db: The SQLite snapshot.
        spaces: The live embedding spaces of the SQLite database.
        dbos_schema: Where DBOS would keep its workflows.
        with_vectors: The database has pgvector: the vectors are copied.

    Returns:
        Rows copied, by table.

    Raises:
        MoveError: The copy failed; the database is empty again.
    """
    where = shown_url(engine.url)
    vectors = PostgresVectorIndex(engine=engine) if with_vectors else None
    try:
        async with engine.begin() as connection:
            return await _copy(connection, db, vectors, spaces, dbos_schema)
    except SQLAlchemyError as exc:
        message = (
            f"Copying into {where} failed: {first_line(exc)}. Nothing was kept: the database "
            "is empty again."
        )
        raise MoveError(message) from exc
    except StartupError as exc:  # the server is too old, or the database not UTF8
        message = f"{exc} Nothing was written to {where}."
        raise MoveError(message) from exc


async def _copy(
    connection: AsyncConnection,
    db: sqlite3.Connection,
    vectors: PostgresVectorIndex | None,
    spaces: Sequence[Space],
    dbos_schema: str,
) -> dict[str, int]:
    """Migrate the empty database, copy every table and the vectors, and check the counts.

    Args:
        connection: The PostgreSQL transaction; it commits only if all of this succeeds.
        db: The SQLite snapshot.
        vectors: The vector store when the database has pgvector, else ``None``.
        spaces: The live embedding spaces of the SQLite database.
        dbos_schema: Where DBOS would keep its workflows.

    Returns:
        Rows copied, by table.

    Raises:
        MoveError: The two schemas differ, a value cannot be converted, or a count differs.
    """
    # The migration's own lock, taken first: a process that started meanwhile has either
    # migrated already (then the database is no longer empty) or waits for this commit.
    await connection.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": MIGRATION_LOCK})
    await refuse_unless_empty_in(connection, dbos_schema)
    await connection.run_sync(upgrade_postgres, MIGRATIONS)
    columns = await target_columns(connection)
    order = copy_order(columns, await references(connection))
    compare_schemas(db, columns)
    rows: dict[str, int] = {}
    for name in order:
        rows[name] = await copy_table(connection, db, name, columns[name])
    await set_sequences(connection, db, columns)
    if vectors is not None:
        for space in spaces:
            await copy_vectors(connection, db, vectors, space)
    elif spaces:  # no pgvector: the space is gone, and a configured model embeds again
        await connection.execute(
            text("UPDATE retrieval_embedding_spaces SET state = :retired WHERE state != :retired"),
            {"retired": SpaceState.RETIRED.value},
        )
    for name, count in rows.items():
        copied = await connection.scalar(select(func.count()).select_from(table(name)))
        if copied != count:
            message = f"{name} holds {copied} rows after the copy, not {count}."
            raise MoveError(message)
    return rows
