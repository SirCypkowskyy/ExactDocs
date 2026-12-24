"""The driver's cursor in the shape of ``sqlite3``'s."""

import sqlite3
from collections.abc import Iterable, Iterator
from typing import Any

from exactdocs.bootstrap.storage.libsql._driver import as_sqlite_errors, expired
from exactdocs.bootstrap.storage.libsql._parameters import Parameters, adapted
from exactdocs.bootstrap.storage.libsql._transaction import TransactionState


class Cursor:
    """A ``sqlite3.Cursor``-shaped cursor over the driver's, for aiosqlite's thread."""

    def __init__(self, connection: TransactionState, inner: Any) -> None:  # ruff: ignore[any-type]
        """Wrap a cursor of the driver.

        Args:
            connection: The connection it belongs to.
            inner: The driver's cursor.
        """
        self._connection = connection
        self._inner = inner

    @property
    def description(self) -> Any:  # ruff: ignore[any-type]
        """The columns of the last statement's rows (DB-API), or ``None``."""
        return self._inner.description

    @property
    def rowcount(self) -> int:
        """The rows the last statement changed, or ``-1`` for a query."""
        return self._inner.rowcount

    @property
    def lastrowid(self) -> int | None:
        """The ``rowid`` of the last row an ``INSERT`` or ``REPLACE`` added."""
        return self._inner.lastrowid

    @property
    def arraysize(self) -> int:
        """Rows ``fetchmany`` returns by default."""
        return self._inner.arraysize

    @arraysize.setter
    def arraysize(self, value: int) -> None:
        """Set the rows ``fetchmany`` returns by default.

        Args:
            value: The number of rows.
        """
        self._inner.arraysize = value

    def execute(self, sql: str, parameters: Parameters = ()) -> Cursor:
        """Run one statement; outside a transaction, again once if the stream had expired.

        Args:
            sql: The statement.
            parameters: Its parameters.

        Returns:
            This cursor.

        Raises:
            OperationalError: The server refused the statement, or dropped the stream of an open
                transaction (which it rolled back).
        """
        values = adapted(parameters)
        retry = not self._connection.in_transaction
        try:
            with as_sqlite_errors():
                self._inner.execute(sql, values)
        except sqlite3.OperationalError as error:
            if not (retry and expired(error)):
                raise
            with as_sqlite_errors():
                self._inner.execute(sql, values)
        return self

    def executemany(self, sql: str, parameters: Iterable[Parameters]) -> Cursor:
        """Run one statement for each set of parameters (one request each).

        Args:
            sql: The statement (``INSERT``, ``UPDATE``, ``DELETE`` or ``REPLACE``).
            parameters: The sets of parameters.

        Returns:
            This cursor.

        Raises:
            OperationalError: The server refused the statement, or dropped the stream of an open
                transaction (which it rolled back).
        """
        rows = [adapted(row) for row in parameters]
        retry = not self._connection.in_transaction
        try:
            with as_sqlite_errors():
                self._inner.executemany(sql, rows)
        except sqlite3.OperationalError as error:
            if not (retry and expired(error)):
                raise
            with as_sqlite_errors():
                self._inner.executemany(sql, rows)
        return self

    def executescript(self, script: str) -> Cursor:
        """Run several statements at once, committing a transaction first (as ``sqlite3``).

        Args:
            script: The statements.

        Returns:
            This cursor.
        """
        with as_sqlite_errors():
            self._inner.executescript(script)
        return self

    def fetchone(self) -> Any:  # ruff: ignore[any-type]
        """Return the next row.

        Returns:
            The row (a tuple), or ``None`` when there is none left.
        """
        return self._inner.fetchone()

    def fetchmany(self, size: int | None = None) -> list[Any]:
        """Return the next rows.

        Args:
            size: How many at most (``arraysize`` when ``None``).

        Returns:
            The rows.
        """
        return self._inner.fetchmany(size)

    def fetchall(self) -> list[Any]:
        """Return every row left.

        Returns:
            The rows.
        """
        return self._inner.fetchall()

    def close(self) -> None:
        """Close the cursor (its rows were all read already)."""
        self._inner.close()

    def __iter__(self) -> Iterator[Any]:
        """Iterate over the rows left.

        Returns:
            The rows.
        """
        return iter(self.fetchall())
