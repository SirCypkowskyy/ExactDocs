"""The open database: its tables, its errors and the write turn."""

import asyncio
import fcntl
import os
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from datetime import timedelta

import lancedb
import pyarrow as pa
from lancedb.db import AsyncConnection
from lancedb.table import AsyncTable

from exactdocs.retrieval.adapters.driven.lancedb_index._database._settings import LanceDBSettings
from exactdocs.retrieval.constants._embedded import (
    LANCEDB_BACKEND,
    LANCEDB_LOCK_FILE,
    LANCEDB_LOCK_POLL_SECONDS,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- connection, turn
class LanceDBConnection:
    """The connection of ``LanceDBStore``, the tables it opened and the turn every write takes."""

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
