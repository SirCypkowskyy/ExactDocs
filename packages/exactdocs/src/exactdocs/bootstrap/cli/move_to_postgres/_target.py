"""Validate the PostgreSQL destination and maintain its sequences and statistics."""

import logging
import sqlite3
from collections.abc import Mapping, Sequence

from pydantic import SecretStr
from sqlalchemy import (
    column,
    func,
    select,
    table,
    text,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.bootstrap.cli.move_to_postgres._records.error import MoveError
from exactdocs.bootstrap.cli.move_to_postgres._records.key import Key
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    MOVE_INTEGER_LIMITS,
    MOVE_TARGET_PREFIXES,
)
from exactdocs.bootstrap.storage.database import shown_url

logger = logging.getLogger(__package__)


def target_settings(settings: Settings, url: str, key: Key) -> Settings:
    """Return the PostgreSQL instance's settings: the same, on ``url``, with the same key.

    Args:
        settings: The SQLite instance's settings.
        url: The PostgreSQL database.
        key: The instance's secret key.

    Returns:
        The settings.

    Raises:
        MoveError: ``url`` is not a PostgreSQL URL.
    """
    try:
        backend = make_url(url).get_backend_name()
    except ArgumentError as exc:
        message = "The target is not a valid database URL (postgresql://user@host/database)."
        raise MoveError(message) from exc
    if backend != "postgresql":
        message = (
            f"The target must be a PostgreSQL database (postgresql://...), not {backend}: "
            "moving to another SQLite file is a copy of the data directory, and libSQL is not "
            "supported."
        )
        raise MoveError(message)
    return settings.model_copy(update={"database_url": url, "secret_key": SecretStr(key.secret)})


async def refuse_unless_empty(engine: AsyncEngine, dbos_schema: str) -> None:
    """Refuse a database that holds ExactDocs tables or DBOS's schema already.

    Args:
        engine: The PostgreSQL database.
        dbos_schema: Where DBOS would keep its workflows (``EXACTDOCS_DBOS_SYSTEM_SCHEMA``).

    Raises:
        MoveError: It is not empty, or cannot be reached.
    """
    where = shown_url(engine.url)
    try:
        async with engine.connect() as connection:
            await refuse_unless_empty_in(connection, dbos_schema)
    except SQLAlchemyError as exc:
        message = f"Cannot reach the PostgreSQL database {where}: {first_line(exc)}."
        raise MoveError(message) from exc


async def refuse_unless_empty_in(connection: AsyncConnection, dbos_schema: str) -> None:
    """Refuse a database that holds ExactDocs tables or DBOS's schema, as ``connection`` sees it.

    Args:
        connection: A connection to the PostgreSQL database.
        dbos_schema: Where DBOS would keep its workflows.

    Raises:
        MoveError: It is not empty.
    """
    found = list(
        (
            await connection.execute(
                text(
                    "SELECT c.relname FROM pg_class c"
                    " WHERE c.relnamespace = current_schema()::regnamespace"
                    " AND c.relkind IN ('r', 'p', 'v', 'm')"
                    " AND (c.relname = 'alembic_version'"
                    "  OR left(c.relname, strpos(c.relname, '_')) = ANY(:prefixes))"
                    " UNION ALL SELECT nspname FROM pg_namespace WHERE nspname = :dbos"
                    " ORDER BY 1 LIMIT 3"
                ),
                {"prefixes": list(MOVE_TARGET_PREFIXES), "dbos": dbos_schema},
            )
        ).scalars()
    )
    if found:
        where = shown_url(connection.engine.url)
        message = (
            f"The PostgreSQL database {where} is not empty: it already holds "
            f"{', '.join(found)}. Move into a new, empty database (CREATE DATABASE ... ENCODING "
            "'UTF8'); to start over after a move, drop that database and create it again."
        )
        raise MoveError(message)


async def set_sequences(
    connection: AsyncConnection, db: sqlite3.Connection, columns: Mapping[str, Mapping[str, str]]
) -> None:
    """Make every sequence hand out IDs above the copied ones, and above SQLite's ``AUTOINCREMENT``.

    A table with ``AUTOINCREMENT`` never reuses the ID of a deleted row; ``sqlite_sequence`` holds
    the highest it gave out, which may be above any row left.

    Args:
        connection: The PostgreSQL transaction.
        db: The SQLite snapshot.
        columns: The tables copied and their columns.
    """
    try:
        given = dict(db.execute("SELECT name, seq FROM sqlite_sequence").fetchall())
    except sqlite3.OperationalError:  # no table has AUTOINCREMENT
        given = {}
    for name, types in columns.items():
        for column_name, data_type in types.items():
            if data_type not in MOVE_INTEGER_LIMITS:
                continue
            sequence = await connection.scalar(
                text("SELECT pg_get_serial_sequence(:table, :column)"),
                {"table": name, "column": column_name},
            )
            if sequence is None:
                continue
            highest = await connection.scalar(
                select(func.coalesce(func.max(column(column_name)), 0)).select_from(table(name))
            )
            following = max(int(highest or 0), int(given.get(name) or 0)) + 1
            await connection.execute(
                text("SELECT setval(:sequence, :next, false)"),
                {"sequence": sequence, "next": following},
            )


async def analyze(engine: AsyncEngine, tables: Sequence[str]) -> None:
    """Give the planner the copied tables' statistics now, not when autovacuum gets to them.

    Freshly filled tables have none, and a search's joins were planned badly without them (see
    ``_PG_VECTOR_ANALYZE`` in ``retrieval.constants``). A failure only costs speed until
    autovacuum runs: it is logged, and the move stands.

    Args:
        engine: The PostgreSQL database, after the copy's commit.
        tables: The tables copied, vector tables included.
    """
    try:
        async with engine.begin() as connection:
            preparer = connection.dialect.identifier_preparer
            for name in tables:
                await connection.exec_driver_sql(f"ANALYZE {preparer.quote(name)}")
    except SQLAlchemyError as exc:
        logger.warning("ANALYZE of the copied tables failed; autovacuum will: %s", exc)


def first_line(error: BaseException) -> str:
    """Return an error's first line: a driver's own detail lines stay out of the message.

    Args:
        error: The error.

    Returns:
        Its first line.
    """
    cause = getattr(error, "orig", None) or error
    lines = str(cause).strip().splitlines()
    return lines[0] if lines else type(cause).__name__
