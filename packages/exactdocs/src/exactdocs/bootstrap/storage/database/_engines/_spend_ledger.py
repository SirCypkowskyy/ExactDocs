"""The one engine a read-only process writes with, held to the AI spend ledger."""

import sqlite3

import aiosqlite
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import ConnectionPoolEntry
from sqlalchemy.util import await_

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    BUSY_TIMEOUT_MS,
    SPEND_LEDGER_TABLES,
    SQLITE_READ_ACTIONS,
    SQLITE_READ_PRAGMAS,
    SQLITE_WRITE_ACTIONS,
)
from exactdocs.bootstrap.storage.database._engines._connects import sqlite_connect_args
from exactdocs.bootstrap.storage.database._engines._postgres import (
    begin_postgres,
    take_postgres_turn,
)
from exactdocs.bootstrap.storage.database._engines._read_only import existing_file
from exactdocs.bootstrap.storage.database._engines._sqlite import begin_sqlite, take_sqlite_turn
from exactdocs.bootstrap.storage.write_turns import WriteTurns


def open_spend_ledger_database(settings: Settings) -> AsyncEngine:
    """Return the one engine a read-only (``serve --stdio``) process writes with: its AI spend.

    The process's other engine stays read-only. On SQLite this one opens the existing file with
    ``mode=rw`` and an authorizer that refuses every write but to ``SPEND_LEDGER_TABLES``, every
    schema change and attachment, and every ``PRAGMA`` but a read of ``SQLITE_READ_PRAGMAS``. On
    PostgreSQL it connects as the same role without ``default_transaction_read_only``: only the
    spend ledger is given it, so the limit there is this code path, not the database. No
    connection is made yet.

    Args:
        settings: The instance's settings.

    Returns:
        The engine.

    Raises:
        StartupError: The database URL is invalid or names no existing database file.
    """
    try:
        url = make_url(settings.effective_database_url)
    except ArgumentError as exc:
        message = "EXACTDOCS_DATABASE_URL is not a valid database URL."
        raise StartupError(message) from exc
    if url.get_backend_name() == "postgresql":
        engine = create_async_engine(
            url,
            pool_pre_ping=True,
            pool_size=1,  # it only adds spend, a few rows now and then
            max_overflow=1,
        )
        WriteTurns().listen(engine, take=take_postgres_turn, other=begin_postgres)
        return engine
    engine = create_async_engine(existing_file(url, mode="rw"), connect_args=sqlite_connect_args())
    event.listen(engine.sync_engine, "connect", _configure_spend_ledger_connection)
    WriteTurns().listen(engine, take=take_sqlite_turn, other=begin_sqlite)
    return engine


def _configure_spend_ledger_connection(
    dbapi_connection: DBAPIConnection, record: ConnectionPoolEntry
) -> None:
    """Make a connection wait for locks, then allow it to write the spend ledger only.

    Args:
        dbapi_connection: SQLAlchemy's adapter over the aiosqlite connection.
        record: The pool's record of it, which holds the aiosqlite connection itself.

    Raises:
        TypeError: The pool's connection is not an aiosqlite one.
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    finally:
        cursor.close()
    driver = record.driver_connection
    if not isinstance(driver, aiosqlite.Connection):
        message = "the spend ledger's SQLite connection is not an aiosqlite connection"
        raise TypeError(message)
    await_(driver.set_authorizer(spend_ledger_authorizer))


def spend_ledger_authorizer(
    action: int, first: str | None, second: str | None, database: str | None, trigger: str | None
) -> int:
    """SQLite authorizer of the spend ledger's connection: reads anywhere, writes to the ledger.

    Args:
        action: What the statement does (``sqlite3.SQLITE_*``).
        first: The table of a read or write, or the PRAGMA's name.
        second: The column, or the value a PRAGMA is set to.
        database: The schema: writes go to ``main`` only, never to a ``temp`` table of the same
            name.
        trigger: The trigger or view the access comes from.

    Returns:
        ``SQLITE_OK`` or ``SQLITE_DENY``.
    """
    del trigger
    if action in SQLITE_READ_ACTIONS:
        return sqlite3.SQLITE_OK
    if action in SQLITE_WRITE_ACTIONS and first in SPEND_LEDGER_TABLES and database == "main":
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and first in SQLITE_READ_PRAGMAS and second is None:
        return sqlite3.SQLITE_OK  # only reads it
    return sqlite3.SQLITE_DENY
