"""The engine on an existing SQLite file that is never written or created."""

from pathlib import Path
from typing import Literal

from sqlalchemy import Connection, event
from sqlalchemy.engine import URL
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import ConnectionPoolEntry

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.constants import BUSY_TIMEOUT_MS
from exactdocs.bootstrap.storage.database._engines._connects import sqlite_connect_args


def open_read_only(url: URL) -> AsyncEngine:
    """Open an existing SQLite file read-only (``mode=ro`` and ``PRAGMA query_only``).

    Args:
        url: The database URL.

    Returns:
        The engine.
    """
    uri = existing_file(url, mode="ro")
    engine = create_async_engine(uri, connect_args=sqlite_connect_args())
    event.listen(engine.sync_engine, "connect", _configure_read_only_connection)
    event.listen(engine.sync_engine, "begin", _begin)
    return engine


def existing_file(url: URL, *, mode: Literal["ro", "rw"]) -> URL:
    """Name an existing SQLite file as a URI opened in this mode; it is never created.

    Args:
        url: The database URL.
        mode: SQLite's ``mode`` URI parameter.

    Returns:
        The file's URI; query parameters of ``EXACTDOCS_DATABASE_URL`` do not carry over.

    Raises:
        StartupError: The URL names an in-memory database, or no file exists.
    """
    if not url.database or url.database == ":memory:":
        message = "Read-only access needs a database file, not an in-memory database."
        raise StartupError(message)
    path = Path(url.database)
    if not path.is_file():
        message = (
            f"No ExactDocs database at {path}. Start `exactdocs serve` once (or run "
            "`exactdocs admin create`) to create it, or set EXACTDOCS_DATA_DIR to the directory "
            "that holds it."
        )
        raise StartupError(message)
    return URL.create(
        url.drivername, database=path.resolve().as_uri(), query={"mode": mode, "uri": "true"}
    )


def _configure_read_only_connection(
    dbapi_connection: DBAPIConnection, _: ConnectionPoolEntry
) -> None:
    """Make a read-only connection wait for locks and refuse every write.

    Args:
        dbapi_connection: The new DB-API connection.
        _: The pool's record of it (unused).
    """
    cursor = dbapi_connection.cursor()
    try:
        # Only what a reader needs: foreign_keys and synchronous matter for writes alone.
        cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        cursor.execute("PRAGMA query_only=ON")  # on top of mode=ro: every write is refused
    finally:
        cursor.close()


def _begin(connection: Connection) -> None:
    """Begin a transaction: ``BEGIN IMMEDIATE`` when the connection asks for one.

    Only a read-only engine, which never writes, begins this way; the others time their turns
    (``WriteTurns``).

    Args:
        connection: The connection whose transaction begins.
    """
    immediate = connection.get_execution_options().get("begin_immediate", False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")
