"""Open the database the settings name, and tell which one an engine is on."""

from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import LIBSQL_DIALECT_DRIVER, LIBSQL_DRIVER
from exactdocs.bootstrap.storage.database._engines._connects import sqlite_connect_args
from exactdocs.bootstrap.storage.database._engines._directory import prepare_directory
from exactdocs.bootstrap.storage.database._engines._libsql import open_libsql
from exactdocs.bootstrap.storage.database._engines._postgres import open_postgres
from exactdocs.bootstrap.storage.database._engines._read_only import open_read_only
from exactdocs.bootstrap.storage.database._engines._sqlite import (
    begin_sqlite,
    check_sqlite,
    configure_connection,
    take_sqlite_turn,
)
from exactdocs.bootstrap.storage.write_turns import WriteTurns


def open_database(
    settings: Settings, *, read_only: bool = False, turns: WriteTurns | None = None
) -> AsyncEngine:
    """Prepare the data directory and return an engine (no connection is made yet).

    ``read_only`` opens an existing database file with ``mode=ro`` and ``PRAGMA query_only``: it
    creates no directory, switches no journal mode and can never write. A missing file is a
    ``StartupError`` naming it.

    Args:
        settings: The instance settings, for the database URL and the data directory.
        read_only: Open an existing SQLite file that can never be written.
        turns: Times the engine's write turns (#700); ``None``: into the global telemetry
            providers, which record nothing while telemetry is off.

    Returns:
        The engine.

    Raises:
        StartupError: The URL is invalid or names another database than SQLite or PostgreSQL;
            the data directory cannot be used; the SQLite library is too old; or, with
            ``read_only``, the database file is missing or the URL is in-memory.
    """
    try:
        url = make_url(settings.effective_database_url)
    except ArgumentError as exc:
        message = "EXACTDOCS_DATABASE_URL is not a valid database URL."
        raise StartupError(message) from exc
    turns = turns or WriteTurns()
    if url.get_backend_name() == "postgresql":
        return open_postgres(url, settings, read_only=read_only, turns=turns)
    if url.drivername == LIBSQL_DRIVER:
        return open_libsql(url, settings, read_only=read_only, turns=turns)
    if url.get_backend_name() != "sqlite":
        message = (
            f"Unsupported database {url.get_backend_name()!r}: use SQLite, PostgreSQL "
            "(postgresql+psycopg://...) or a libSQL server (libsql://host)."
        )
        raise StartupError(message)
    check_sqlite()
    if read_only:
        return open_read_only(url)
    prepare_directory(settings.data_dir)
    if url.database and url.database != ":memory:":
        prepare_directory(Path(url.database).parent)
    # isolation_level=None: SQLAlchemy emits BEGIN itself (`WriteTurns.listen`), so DDL is
    # transactional too, and the PRAGMAs below run in autocommit mode (WAL cannot be set inside
    # a transaction).
    engine = create_async_engine(url, connect_args=sqlite_connect_args())
    event.listen(engine.sync_engine, "connect", configure_connection)
    turns.listen(engine, take=take_sqlite_turn, other=begin_sqlite)
    return engine


def is_libsql(engine: AsyncEngine) -> bool:
    """Tell whether the engine is on a libSQL server (#474).

    Args:
        engine: The database engine.

    Returns:
        ``True`` for libSQL, ``False`` for a SQLite file and for PostgreSQL.
    """
    return engine.dialect.driver == LIBSQL_DIALECT_DRIVER


def is_postgres(engine: AsyncEngine) -> bool:
    """Tell whether the engine is on PostgreSQL.

    Args:
        engine: The database engine.

    Returns:
        ``True`` for PostgreSQL, ``False`` for SQLite.
    """
    return engine.dialect.name == "postgresql"
