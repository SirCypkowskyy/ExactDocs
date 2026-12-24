"""The database file: one connection, used from one worker thread."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import duckdb

from exactdocs.retrieval.adapters.driven.duckdb_index._errors import lock_holder
from exactdocs.retrieval.adapters.driven.duckdb_index._extension import fts_extension
from exactdocs.retrieval.adapters.driven.duckdb_index._queries import Connection, one_row
from exactdocs.retrieval.constants._embedded._duckdb import (
    DUCKDB_LOCK_HELD,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError

type Config = dict[str, str | bool | int | float | list[str]]


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class DuckDBFile:
    """One DuckDB database file, opened at start, used from one worker thread at a time."""

    name: str
    """The backend's registered name, for messages."""
    path: Path
    """The database file."""
    config: Config
    """What the file is opened with (``DUCKDB_CONFIG`` plus the options)."""
    connection: Connection | None = None
    """The open connection; ``None`` before ``open`` and after ``close``."""
    executor: ThreadPoolExecutor | None = None
    """The single thread every statement runs on, so the event loop never waits for DuckDB."""

    def connect(self, *, fts: bool) -> None:
        """Open the file (and load the ``fts`` extension from its installed file).

        Args:
            fts: Load the ``fts`` extension too.

        Raises:
            IndexBackendUnavailableError: The file cannot be opened (another process holds it,
                or its folder is missing), or the extension is not installed.
        """
        if not self.path.parent.is_dir():
            reason = f"the folder of {self.path} does not exist"
            raise IndexBackendUnavailableError(self.name, reason)
        try:
            connection = duckdb.connect(str(self.path), config=self.config)
        except duckdb.Error as error:
            if DUCKDB_LOCK_HELD in str(error):
                reason = (
                    f"{self.path} is open in {lock_holder(error)}. DuckDB lets one process "
                    "write a database file: run one ExactDocs process on it (WEB_CONCURRENCY=1), "
                    "and stop the server before `exactdocs index check` or `exactdocs index "
                    "rebuild`"
                )
                raise IndexBackendUnavailableError(self.name, reason) from error
            raise IndexBackendUnavailableError(self.name, f"{self.path}: {error}") from error
        try:
            if fts:
                version = str(one_row(connection, "PRAGMA version")[0])
                quoted = str(fts_extension(version)).replace("'", "''")
                connection.execute(f"LOAD '{quoted}'")
        except (duckdb.Error, FileNotFoundError) as error:
            connection.close()
            reason = f"the fts extension did not load: {error} (pip install 'exactdocs[duckdb]')"
            raise IndexBackendUnavailableError(self.name, reason) from error
        self.connection = connection

    async def open(self, prepare: Callable[[Connection], None], *, fts: bool) -> None:
        """Start the worker thread, open the file and create the tables it lacks.

        Args:
            prepare: Creates the backend's tables (runs on the worker thread).
            fts: Load the ``fts`` extension.
        """
        if self.executor is None:
            self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="duckdb-index")
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(self.executor, lambda: self.connect(fts=fts))
        await self.run(prepare)

    async def close(self) -> None:
        """Close the connection and stop the worker thread."""
        executor, connection = self.executor, self.connection
        self.executor = self.connection = None
        if executor is None:
            return
        if connection is not None:
            await asyncio.get_running_loop().run_in_executor(executor, connection.close)
        executor.shutdown(wait=True)

    async def run[T](self, work: Callable[[Connection], T]) -> T:
        """Run statements on the worker thread.

        Args:
            work: What to run, given the connection.

        Returns:
            What ``work`` returns.

        Raises:
            IndexBackendUnavailableError: The file is not open, or DuckDB failed.
        """
        connection, executor = self.connection, self.executor
        if connection is None or executor is None:
            raise IndexBackendUnavailableError(self.name, "the database file is not open")
        try:
            return await asyncio.get_running_loop().run_in_executor(executor, work, connection)
        except duckdb.Error as error:
            reason = f"{type(error).__name__}: {error}"
            raise IndexBackendUnavailableError(self.name, reason) from error
