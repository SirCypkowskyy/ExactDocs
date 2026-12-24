"""The engine of a local file."""

import asyncio
import importlib
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from exactdocs.retrieval.adapters.driven.libsql_index._engines._cursor import Cursor
from exactdocs.retrieval.adapters.driven.libsql_index._engines._errors import StatementError
from exactdocs.retrieval.adapters.driven.libsql_index._engines._protocol import Row, Statement
from exactdocs.retrieval.adapters.driven.libsql_index._engines._rows import fetched
from exactdocs.retrieval.constants._embedded import LIBSQL_BACKEND, LIBSQL_BUSY_TIMEOUT_MS
from exactdocs.retrieval.errors import IndexBackendUnavailableError


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- the open connection
class FileEngine:
    """A local libSQL file, through the ``libsql`` package, on one thread of its own."""

    path: str
    """The database file."""
    connection: Any = field(default=None, init=False, repr=False)
    """The ``libsql`` connection, used on ``executor``'s thread only."""
    executor: ThreadPoolExecutor | None = field(default=None, init=False, repr=False)
    """The thread every call runs on, between ``open`` and ``close``."""

    async def open(self) -> None:
        """Open (or create) the file in WAL mode, on the backend's thread."""
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="exactdocs-libsql")
        await self._call(self._connect)

    async def close(self) -> None:
        """Close the connection and stop the thread."""
        if self.executor is None:
            return
        try:
            await self._call(self._disconnect)
        finally:
            self.executor.shutdown(wait=False)
            self.executor = None

    async def run(self, statements: Sequence[Statement], *, atomic: bool) -> list[list[Row]]:
        """Run the statements on the backend's thread; in a transaction when ``atomic``.

        Args:
            statements: The SQL and its positional arguments, each.
            atomic: Run them in one write transaction.

        Returns:
            Each statement's rows.
        """
        if not statements:
            return []
        return await self._call(lambda: self._run(statements, atomic=atomic))

    async def _call[T](self, work: Callable[[], T]) -> T:
        """Run ``work`` on the backend's thread.

        Args:
            work: A function without arguments.

        Returns:
            What it returned.

        Raises:
            IndexBackendUnavailableError: The backend is not open.
            StatementError: The driver raised (a statement failed, or the file cannot be used).
        """
        if self.executor is None:
            raise IndexBackendUnavailableError(LIBSQL_BACKEND, "not open")
        try:
            return await asyncio.get_running_loop().run_in_executor(self.executor, work)
        except Exception as error:  # ruff: ignore[catch-exception-or-base-exception] -- the driver's own types and ValueError
            raise StatementError(str(error) or type(error).__name__) from None

    def _connect(self) -> None:
        """Open the file (on the backend's thread)."""
        driver: Any = importlib.import_module("libsql")
        self.connection = driver.connect(self.path, isolation_level=None)
        cursor = self.connection.cursor()
        cursor.execute(f"PRAGMA busy_timeout={LIBSQL_BUSY_TIMEOUT_MS}")
        cursor.execute("PRAGMA journal_mode=WAL")

    def _disconnect(self) -> None:
        """Close the file (on the backend's thread)."""
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def _run(self, statements: Sequence[Statement], *, atomic: bool) -> list[list[Row]]:
        """Run the statements (on the backend's thread).

        Args:
            statements: The SQL and its positional arguments, each.
            atomic: Run them in one write transaction.

        Returns:
            Each statement's rows.
        """
        cursor: Cursor = self.connection.cursor()
        if not atomic:
            return [fetched(cursor, sql, args) for sql, args in statements]
        cursor.execute("BEGIN IMMEDIATE", ())
        try:
            found = [fetched(cursor, sql, args) for sql, args in statements]
        except BaseException:
            cursor.execute("ROLLBACK", ())
            raise
        cursor.execute("COMMIT", ())
        return found
