"""The engine on a libSQL server (#474), and the dialect's registration."""

import importlib.util

from sqlalchemy import event
from sqlalchemy.dialects import registry
from sqlalchemy.engine import URL
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import ConnectionPoolEntry

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    LIBSQL_DIALECT_CLASS,
    LIBSQL_DIALECT_MODULE,
    LIBSQL_DIALECT_NAME,
    LIBSQL_DRIVER_MODULE,
)
from exactdocs.bootstrap.storage.database._engines._directory import prepare_directory
from exactdocs.bootstrap.storage.database._engines._sqlite import begin_sqlite, take_sqlite_turn
from exactdocs.bootstrap.storage.write_turns import WriteTurns

# `sqlite+libsql://` (#474): SQLAlchemy imports the dialect's module only when an engine names it.
registry.register(LIBSQL_DIALECT_NAME, LIBSQL_DIALECT_MODULE, LIBSQL_DIALECT_CLASS)


def open_libsql(url: URL, settings: Settings, *, read_only: bool, turns: WriteTurns) -> AsyncEngine:
    """Return an engine on a libSQL server, SQLite's dialect over Turso's driver (#474).

    The server keeps WAL, ``synchronous`` and its own wait for the write lock (it refuses those
    PRAGMAs); foreign keys are switched on for each connection, as on a SQLite file. Nothing
    connects yet.

    Args:
        url: The database URL (``sqlite+libsql://host[:port][?tls=0&authToken=...]``).
        settings: The instance's settings (the data directory is still prepared: git's work
            folders, ``known_hosts`` and the job worker's ``jobs.sqlite`` live there).
        read_only: Refused: a libSQL server cannot hold one connection to reads only.
        turns: Times the engine's write turns.

    Returns:
        The engine.

    Raises:
        StartupError: Read-only access, a URL without a host, or the extra is not installed.
    """
    if read_only:
        message = (
            "A libSQL server cannot be opened read-only (`serve --stdio` and the read-only "
            "commands): run `exactdocs serve` and connect over HTTP (/mcp) instead."
        )
        raise StartupError(message)
    if not url.host or url.database:
        message = (
            "EXACTDOCS_DATABASE_URL must name the libSQL server only: "
            "libsql://host[:port][?authToken=...], with ?tls=0 for plain HTTP."
        )
        raise StartupError(message)
    if importlib.util.find_spec(LIBSQL_DRIVER_MODULE) is None:
        message = (
            "A libSQL database needs the libsql-database extra: "
            "pip install 'exactdocs[libsql-database]' "
            "(or uvx --from 'exactdocs[libsql-database]' exactdocs serve)."
        )
        raise StartupError(message)
    prepare_directory(settings.data_dir)
    engine = create_async_engine(url)
    event.listen(engine.sync_engine, "connect", _configure_libsql_connection)
    turns.listen(engine, take=take_sqlite_turn, other=begin_sqlite)
    return engine


def _configure_libsql_connection(dbapi_connection: DBAPIConnection, _: ConnectionPoolEntry) -> None:
    """Switch foreign keys on for a new connection to a libSQL server (its default, made sure).

    Args:
        dbapi_connection: The new DB-API connection.
        _: The pool's record of it (unused).
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()
