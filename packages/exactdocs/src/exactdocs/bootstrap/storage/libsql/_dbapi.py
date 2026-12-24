"""The DB-API module SQLAlchemy connects through."""

import sqlite3
from typing import Any, cast

import aiosqlite
from sqlalchemy.connectors.asyncio import AsyncIODBAPIConnection
from sqlalchemy.dialects.sqlite.aiosqlite import (
    AsyncAdapt_aiosqlite_connection,
    AsyncAdapt_aiosqlite_dbapi,
)
from sqlalchemy.util import await_

from exactdocs.bootstrap.storage.constants import LIBSQL_CHUNK_ROWS
from exactdocs.bootstrap.storage.libsql._connection import Connection
from exactdocs.bootstrap.storage.libsql._driver import as_sqlite_errors, driver


class LibsqlDbapi(AsyncAdapt_aiosqlite_dbapi):
    """SQLAlchemy's aiosqlite DB-API adaption, connecting to a libSQL server instead of a file."""

    def connect(self, *arg: Any, **kw: Any) -> AsyncAdapt_aiosqlite_connection:  # ruff: ignore[any-type]
        """Open a connection: a stream on the server, driven on a thread of its own.

        Args:
            *arg: Unused (the dialect passes keywords only).
            **kw: ``url`` (``https://host[:port]``) and ``auth_token``.

        Returns:
            SQLAlchemy's async adaption of the connection.
        """
        del arg
        url, token = kw["url"], kw.get("auth_token")

        def connector() -> sqlite3.Connection:
            """Open the driver's connection, on aiosqlite's thread.

            Returns:
                The connection, shaped as ``sqlite3``'s.
            """
            with as_sqlite_errors():
                inner = driver().connect(url, auth_token=token, isolation_level=None)
            # Duck-typed: aiosqlite calls the methods of sqlite3.Connection that it has.
            return cast("sqlite3.Connection", Connection(inner))

        connection = aiosqlite.Connection(connector, LIBSQL_CHUNK_ROWS)
        # As SQLAlchemy does for aiosqlite: a forgotten connection never holds the exit.
        connection._thread.daemon = True  # ruff: ignore[private-member-access] (aiosqlite's thread)
        opened = cast("AsyncIODBAPIConnection", await_(connection))
        return AsyncAdapt_aiosqlite_connection(self, opened)
