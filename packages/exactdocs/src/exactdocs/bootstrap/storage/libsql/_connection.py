"""The driver's connection in the shape of ``sqlite3``'s."""

import sqlite3
from collections.abc import Callable, Iterable
from typing import Any, Literal

from exactdocs.bootstrap.storage.constants import LIBSQL_CLIENT_FUNCTIONS
from exactdocs.bootstrap.storage.libsql._cursor import Cursor
from exactdocs.bootstrap.storage.libsql._driver import as_sqlite_errors
from exactdocs.bootstrap.storage.libsql._parameters import Parameters


class Connection:
    """A ``sqlite3.Connection``-shaped connection over the driver's, for aiosqlite's thread."""

    def __init__(self, inner: Any) -> None:  # ruff: ignore[any-type]
        """Wrap a connection of the driver.

        Args:
            inner: The driver's connection, opened with ``isolation_level=None``.
        """
        self._inner = inner

    @property
    def in_transaction(self) -> bool:
        """Whether a transaction is open, as the server last said."""
        return self._inner.in_transaction

    @property
    def isolation_level(self) -> str | None:
        """``None``: SQLAlchemy (``database``'s ``begin`` listener) begins every transaction."""
        return self._inner.isolation_level

    @isolation_level.setter
    def isolation_level(self, value: Literal["DEFERRED", "IMMEDIATE", "EXCLUSIVE"] | None) -> None:
        """Set how the driver begins a transaction on its own (``None``: never).

        Args:
            value: The mode of the ``BEGIN`` the driver issues itself.
        """
        self._inner.isolation_level = value

    @property
    def row_factory(self) -> Any:  # ruff: ignore[any-type]
        """The driver's row factory (``None``: tuples)."""
        return self._inner.row_factory

    @row_factory.setter
    def row_factory(self, value: Any) -> None:  # ruff: ignore[any-type]
        """Set the driver's row factory.

        Args:
            value: The factory, or ``None``.
        """
        self._inner.row_factory = value

    @property
    def text_factory(self) -> Any:  # ruff: ignore[any-type]
        """How text comes back (always ``str``)."""
        return self._inner.text_factory

    @text_factory.setter
    def text_factory(self, value: Any) -> None:  # ruff: ignore[any-type]
        """Set how text comes back.

        Args:
            value: The factory.
        """
        self._inner.text_factory = value

    def cursor(self) -> Cursor:
        """Open a cursor.

        Returns:
            The cursor.
        """
        with as_sqlite_errors():
            return Cursor(self, self._inner.cursor())

    def execute(self, sql: str, parameters: Parameters = ()) -> Cursor:
        """Run one statement on a new cursor.

        Args:
            sql: The statement.
            parameters: Its parameters.

        Returns:
            The cursor.
        """
        return self.cursor().execute(sql, parameters)

    def executemany(self, sql: str, parameters: Iterable[Parameters]) -> Cursor:
        """Run one statement for each set of parameters, on a new cursor.

        Args:
            sql: The statement.
            parameters: The sets of parameters.

        Returns:
            The cursor.
        """
        return self.cursor().executemany(sql, parameters)

    def executescript(self, script: str) -> Cursor:
        """Run several statements at once, on a new cursor.

        Args:
            script: The statements.

        Returns:
            The cursor.
        """
        return self.cursor().executescript(script)

    def commit(self) -> None:
        """Commit the open transaction, if any."""
        with as_sqlite_errors():
            self._inner.commit()

    def rollback(self) -> None:
        """Roll the open transaction back, if any."""
        with as_sqlite_errors():
            self._inner.rollback()

    def close(self) -> None:
        """Close the stream on the server (an open transaction is rolled back)."""
        with as_sqlite_errors():
            self._inner.close()

    def create_function(
        self, name: str, narg: int, func: Callable[..., Any] | None, *, deterministic: bool = False
    ) -> None:
        """Accept SQLAlchemy's own functions without registering them; refuse any other.

        Args:
            name: The SQL function's name.
            narg: Its number of arguments.
            func: Its implementation in Python.
            deterministic: Whether it is deterministic.

        Raises:
            sqlite3.NotSupportedError: A function other than SQLAlchemy's (``regexp``,
                ``floor``): a libSQL server cannot call this process.
        """
        del narg, func, deterministic
        if name.lower() not in LIBSQL_CLIENT_FUNCTIONS:
            message = f"a libSQL server cannot call the Python function {name!r}"
            raise sqlite3.NotSupportedError(message)
