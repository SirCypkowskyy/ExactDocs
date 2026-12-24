"""The store: tables made with their indexes, and rows indexed once writes go quiet."""

import asyncio
import fcntl
import logging
import os
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass, field
from datetime import timedelta

import lancedb
import pyarrow as pa
from lancedb.db import AsyncConnection
from lancedb.index import Bitmap
from lancedb.table import AsyncTable

from exactdocs.retrieval.adapters.driven.lancedb_index._database._settings import LanceDBSettings
from exactdocs.retrieval.adapters.driven.lancedb_index._schema import table_schema, words_index
from exactdocs.retrieval.constants._embedded import (
    LANCEDB_BACKEND,
    LANCEDB_LOCK_FILE,
    LANCEDB_LOCK_POLL_SECONDS,
    LANCEDB_OPTIMIZE_DELAY_SECONDS,
    LANCEDB_OPTIMIZE_ROWS,
    LANCEDB_WORD_COLUMNS,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- connection, turn
class LanceDBStore:
    """One LanceDB database, opened at start, and the write turn every writer takes.

    Each write runs under ``writing()``: one at a time in this process, and, on a local
    directory, one at a time across processes (an exclusive ``flock`` on the lock file). Rows
    written are searched at once (by a scan until indexed); a quiet moment after the last write,
    or ``LANCEDB_OPTIMIZE_ROWS`` rows, adds them to the indexes and compacts the table.
    """

    settings: LanceDBSettings
    """The options."""
    name: str = LANCEDB_BACKEND
    """The registered name, for messages."""
    _db: AsyncConnection | None = field(default=None, init=False)
    """The connection, once opened."""
    _lock: int | None = field(default=None, init=False)
    """The open lock file (a local directory only)."""
    _turn: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)
    """Serialises this process's writes."""
    _tables: dict[str, AsyncTable] = field(default_factory=dict, init=False)
    """Open tables, by name."""
    _indexed: set[str] = field(default_factory=set, init=False)
    """Tables whose indexes this process made sure of (a write made them, or found them)."""
    _pending: dict[str, int] = field(default_factory=dict, init=False)
    """Rows written to each table since its indexes were last brought up to date."""
    _timer: asyncio.TimerHandle | None = field(default=None, init=False)
    """Starts ``_settle`` once writes went quiet; pushed back by each write."""
    _settler: asyncio.Task[None] | None = field(default=None, init=False)
    """The background task that indexes pending rows."""

    async def open(self) -> None:
        """Connect, and check the database answers (``IndexBackendUnavailableError`` if not)."""
        if self._db is not None:
            return
        self._turn = asyncio.Lock()  # bound to the event loop that serves
        with self.guard(f"opening {self.settings.uri}"):
            local = self.settings.local
            if local is not None:
                await asyncio.to_thread(local.mkdir, parents=True, exist_ok=True)
                self._lock = await asyncio.to_thread(
                    os.open, local / LANCEDB_LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600
                )
            self._db = await lancedb.connect_async(
                self.settings.uri,
                read_consistency_interval=timedelta(seconds=self.settings.read_consistency),
                storage_options=dict(self.settings.storage_options) or None,
            )
            await self.tables()

    async def close(self) -> None:
        """Index what is pending, then release the connection and the lock file."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._settler is not None:
            with suppress(asyncio.CancelledError):
                await self._settler  # an optimisation half done is not stopped midway
            self._settler = None
        if self._db is not None and any(self._pending.values()):
            try:
                async with self.writing():
                    await self._optimize_pending()
            except IndexBackendUnavailableError as error:
                logger.warning("LanceDB: rows left to index at the next write: %s", error)
        for table in self._tables.values():
            table.close()
        self._tables.clear()
        if self._db is not None:
            self._db.close()
            self._db = None
        if self._lock is not None:
            os.close(self._lock)
            self._lock = None

    @contextmanager
    def guard(self, doing: str = "") -> Generator[None]:
        """Turn LanceDB's errors into ``IndexBackendUnavailableError`` (the error type only).

        Open tables are forgotten, so a table another process dropped or made again is opened
        afresh next time.

        Args:
            doing: What was being done, for the message (never a credential).

        Yields:
            Nothing.

        Raises:
            IndexBackendUnavailableError: LanceDB, Arrow or the storage failed.
        """
        try:
            yield
        except IndexBackendUnavailableError:
            raise
        except (OSError, RuntimeError, ValueError, TypeError, pa.ArrowException) as error:
            self._tables.clear()
            reason = f"{type(error).__name__} {doing}".strip()
            raise IndexBackendUnavailableError(self.name, reason) from error

    def _connected(self) -> AsyncConnection:
        """Return the connection.

        Returns:
            The connection.

        Raises:
            IndexBackendUnavailableError: ``open()`` was not called.
        """
        if self._db is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        return self._db

    async def tables(self, prefix: str = "") -> list[str]:
        """List the database's tables.

        Args:
            prefix: Only those whose name starts with it.

        Returns:
            Their names.
        """
        return [name async for name in self._connected().list_tables() if name.startswith(prefix)]

    async def table(self, name: str) -> AsyncTable | None:
        """Open a table.

        Args:
            name: Its name.

        Returns:
            The table; ``None`` when it does not exist (nothing was written to it yet).
        """
        if (table := self._tables.get(name)) is not None:
            return table
        try:
            table = await self._connected().open_table(name)
        except ValueError:  # "Table '...' was not found"
            return None
        self._tables[name] = table
        return table

    async def made(self, name: str, dimensions: int | None) -> AsyncTable:
        """Open a table, making it (with its indexes) first if it does not exist; in a write.

        Args:
            name: Its name.
            dimensions: A space's dimensions; ``None`` for the search table.

        Returns:
            The table.

        Raises:
            IndexBackendUnavailableError: An existing space table holds vectors of other
                dimensions (another instance with the same prefix).
        """
        table = await self.table(name)
        if table is None:
            table = await self._connected().create_table(
                name, schema=table_schema(dimensions), exist_ok=True
            )
            self._tables[name] = table
        elif dimensions is not None:
            held = (await table.schema()).field("vector").type.list_size
            if held != dimensions:
                reason = (
                    f"the table {name} holds vectors of {held} dimensions, the space has "
                    f"{dimensions}: another instance uses the table prefix "
                    f"{self.settings.prefix!r}"
                )
                raise IndexBackendUnavailableError(self.name, reason)
        if name not in self._indexed:
            # Also after a stop between making the table and its indexes.
            have = {column for index in await table.list_indices() for column in index.columns}
            if "manifest_id" not in have:
                await table.create_index("manifest_id", config=Bitmap())
            for column in LANCEDB_WORD_COLUMNS:
                if column not in have:
                    await table.create_index(column, config=words_index())
            self._indexed.add(name)
        return table

    @asynccontextmanager
    async def writing(self) -> AsyncGenerator[None]:
        """Take the write turn: this process's, and the directory's lock across processes.

        ``IndexBackendUnavailableError`` when another process kept the lock past
        ``lock_timeout``.

        Yields:
            Nothing; the turn is held until the block ends.
        """
        async with self._turn:
            await self._take_lock()
            try:
                yield
            finally:
                if self._lock is not None:
                    fcntl.flock(self._lock, fcntl.LOCK_UN)

    async def _take_lock(self) -> None:
        """Wait for the directory's write lock (a local directory only).

        Raises:
            IndexBackendUnavailableError: Another process kept it past ``lock_timeout``.
        """
        if self._lock is None:
            return
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.settings.lock_timeout
        while True:
            try:
                fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if loop.time() >= deadline:
                    reason = (
                        f"another process kept the write lock ({LANCEDB_LOCK_FILE} in "
                        f"{self.settings.local}) for {self.settings.lock_timeout:g} s"
                    )
                    raise IndexBackendUnavailableError(self.name, reason) from None
                await asyncio.sleep(LANCEDB_LOCK_POLL_SECONDS)
            else:
                return

    async def wrote(self, name: str, rows: int) -> None:
        """Note rows written to a table (in a write); index them now if enough are pending.

        Args:
            name: The table.
            rows: How many rows were written or deleted (at least 1).
        """
        self._pending[name] = self._pending.get(name, 0) + max(rows, 1)
        if self._pending[name] >= LANCEDB_OPTIMIZE_ROWS:
            try:
                await self._optimize(name)
            except IndexBackendUnavailableError as error:  # the rows are written: no retry
                logger.warning(
                    "LanceDB: indexing the rows written failed, retried later: %s", error
                )
        if self._timer is not None:
            self._timer.cancel()
        self._timer = asyncio.get_running_loop().call_later(
            LANCEDB_OPTIMIZE_DELAY_SECONDS, self._start_settling
        )

    def _start_settling(self) -> None:
        """Start indexing the pending rows in the background (unless it is already running)."""
        self._timer = None
        if self._settler is None or self._settler.done():
            self._settler = asyncio.get_running_loop().create_task(self._settle())

    async def drop(self, name: str) -> None:
        """Drop a table, if it exists (in a write).

        Args:
            name: The table.
        """
        self._tables.pop(name, None)
        self._pending.pop(name, None)
        self._indexed.discard(name)
        await self._connected().drop_table(name, ignore_missing=True)

    async def _settle(self) -> None:
        """Index the pending rows, writes having gone quiet; a failure is logged and kept."""
        try:
            async with self.writing():
                await self._optimize_pending()
        except IndexBackendUnavailableError as error:
            logger.warning("LanceDB: indexing the rows written failed, retried later: %s", error)

    async def _optimize_pending(self) -> None:
        """Index every table's pending rows (in a write)."""
        for name in [n for n, rows in self._pending.items() if rows]:
            await self._optimize(name)

    async def _optimize(self, name: str) -> None:
        """Add a table's new rows to its indexes and compact it (in a write).

        Args:
            name: The table.
        """
        with self.guard():
            table = await self.table(name)
            if table is not None:
                await table.optimize()
        self._pending[name] = 0
