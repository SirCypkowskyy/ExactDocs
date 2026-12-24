"""SQLite's dialect on a libSQL server."""

import sqlite3

import aiosqlite
from sqlalchemy import pool
from sqlalchemy.dialects.sqlite.aiosqlite import AsyncAdapt_aiosqlite_dbapi, SQLiteDialect_aiosqlite
from sqlalchemy.engine import URL
from sqlalchemy.engine.interfaces import ConnectArgsType

from exactdocs.bootstrap.storage.constants import LIBSQL_DIALECT_DRIVER
from exactdocs.bootstrap.storage.libsql._dbapi import LibsqlDbapi
from exactdocs.bootstrap.storage.libsql._url import auth_token, server_url


class LibsqlDialect(SQLiteDialect_aiosqlite):
    """SQLite's async dialect on a libSQL server (``sqlite+libsql://host[:port]``)."""

    driver = LIBSQL_DIALECT_DRIVER
    supports_statement_cache = True
    supports_server_side_cursors = False

    @classmethod
    def import_dbapi(cls) -> AsyncAdapt_aiosqlite_dbapi:
        """Return the DB-API module SQLAlchemy calls ``connect`` on.

        Returns:
            The aiosqlite adaption, connecting to the server.
        """
        return LibsqlDbapi(aiosqlite, sqlite3)

    @classmethod
    def get_pool_class(cls, url: URL) -> type[pool.Pool]:
        """Pool connections as for a SQLite file: each connection is a stream on the server.

        Args:
            url: The database URL.

        Returns:
            The async queue pool.
        """
        del url
        return pool.AsyncAdaptedQueuePool

    def create_connect_args(self, url: URL) -> ConnectArgsType:
        """Turn the URL into the driver's arguments.

        Args:
            url: ``sqlite+libsql://host[:port][?tls=0&authToken=...]``.

        Returns:
            No positional argument; ``url`` and ``auth_token``.
        """
        return [], {"url": server_url(url), "auth_token": auth_token(url)}
