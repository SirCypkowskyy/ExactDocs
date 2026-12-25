"""What a writable SQLite connection is set to, and how its transactions begin."""

import sqlite3
import time

from sqlalchemy import Connection
from sqlalchemy.engine.interfaces import DBAPIConnection, DBAPICursor
from sqlalchemy.pool import ConnectionPoolEntry

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.constants import BUSY_TIMEOUT_MS, MIN_SQLITE


def check_sqlite() -> None:
    """Refuse a SQLite library older than ``MIN_SQLITE``.

    Raises:
        StartupError: The SQLite this Python is built against is too old.
    """
    if sqlite3.sqlite_version_info < MIN_SQLITE:
        message = (
            f"SQLite {sqlite3.sqlite_version} is too old: ExactDocs needs "
            f"{'.'.join(map(str, MIN_SQLITE))} or newer. Use a Python built against a newer SQLite "
            "(uv's managed Python or the Docker image)."
        )
        raise StartupError(message)


def configure_connection(dbapi_connection: DBAPIConnection, _: ConnectionPoolEntry) -> None:
    """Set a new SQLite connection up: busy timeout, WAL, ``synchronous`` and foreign keys.

    Args:
        dbapi_connection: The new DB-API connection.
        _: The pool's record of it (unused).
    """
    cursor = dbapi_connection.cursor()
    try:
        # First, so the statements below wait for a lock instead of failing at once.
        cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        _enable_wal(cursor)  # readers don't block the writer
        cursor.execute("PRAGMA synchronous=NORMAL")  # safe with WAL, much faster
        cursor.execute("PRAGMA foreign_keys=ON")  # per connection; used within a domain only
    finally:
        cursor.close()


def _enable_wal(cursor: DBAPICursor) -> None:
    """Switch the file to WAL (persistent, so only the first connection ever changes anything).

    Leaving rollback mode needs an exclusive lock, and SQLite returns SQLITE_BUSY for it at once
    without calling the busy handler when two connections race for it (each holds a shared lock
    the other waits on), so ``busy_timeout`` does not cover this statement. Retry it ourselves
    for as long as that timeout; the losers then find the file already in WAL.

    Args:
        cursor: A cursor of the new connection.

    Raises:
        OperationalError: The switch failed for another reason than a busy file, or the file
            stayed busy for longer than ``BUSY_TIMEOUT_MS``.
    """
    deadline = time.monotonic() + BUSY_TIMEOUT_MS / 1000
    while True:
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY or time.monotonic() >= deadline:
                raise
            # Blocking sleep is deliberate: this is a sync connect listener, and it only runs
            # on the first connections to a new file (afterwards the pragma is a no-op).
            time.sleep(0.01)
        else:
            return


def begin_sqlite(connection: Connection) -> None:
    """Begin a SQLite transaction that does not ask for the write turn.

    Args:
        connection: The connection whose transaction begins.
    """
    connection.exec_driver_sql("BEGIN")


def take_sqlite_turn(connection: Connection) -> None:
    """Begin a SQLite transaction with the file's one write lock (``BEGIN IMMEDIATE``).

    It waits for another writer at most ``BUSY_TIMEOUT_MS`` (the connection's ``busy_timeout``).

    Args:
        connection: The connection whose transaction begins.
    """
    connection.exec_driver_sql("BEGIN IMMEDIATE")
