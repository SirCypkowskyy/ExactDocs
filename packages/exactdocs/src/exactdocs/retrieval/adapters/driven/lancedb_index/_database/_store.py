"""The store: tables made with their indexes, and rows indexed once writes go quiet."""

import asyncio
import logging
import os
from contextlib import suppress
from dataclasses import dataclass, field

from lancedb.index import Bitmap
from lancedb.table import AsyncTable

from exactdocs.retrieval.adapters.driven.lancedb_index._database._connection import (
    LanceDBConnection,
)
from exactdocs.retrieval.adapters.driven.lancedb_index._schema import table_schema, words_index
from exactdocs.retrieval.constants._embedded import (
    LANCEDB_OPTIMIZE_DELAY_SECONDS,
    LANCEDB_OPTIMIZE_ROWS,
    LANCEDB_WORD_COLUMNS,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- connection, turn
class LanceDBStore(LanceDBConnection):
    """One LanceDB database, opened at start, and the write turn every writer takes.

    Each write runs under ``writing()``: one at a time in this process, and, on a local
    directory, one at a time across processes (an exclusive ``flock`` on the lock file). Rows
    written are searched at once (by a scan until indexed); a quiet moment after the last write,
    or ``LANCEDB_OPTIMIZE_ROWS`` rows, adds them to the indexes and compacts the table.
    """

    _indexed: set[str] = field(default_factory=set, init=False)
    """Tables whose indexes this process made sure of (a write made them, or found them)."""
    _pending: dict[str, int] = field(default_factory=dict, init=False)
    """Rows written to each table since its indexes were last brought up to date."""
    _timer: asyncio.TimerHandle | None = field(default=None, init=False)
    """Starts ``_settle`` once writes went quiet; pushed back by each write."""
    _settler: asyncio.Task[None] | None = field(default=None, init=False)
    """The background task that indexes pending rows."""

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
