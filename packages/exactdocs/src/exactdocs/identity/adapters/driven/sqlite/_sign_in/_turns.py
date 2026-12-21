"""How each read-then-write of the sign-in throttle takes its turn on its keys."""

import asyncio
import weakref
from collections.abc import AsyncGenerator, Iterable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._sign_in._turn_queue import TurnQueue
from exactdocs.identity.adapters.driven.sqlite._sign_in._turn_timeout import TurnTimeoutError
from exactdocs.identity.constants import MAX_CONCURRENT_SIGN_IN_TURNS, SIGN_IN_TURN_TIMEOUT
from exactdocs.identity.constants._sqlite import _LOCK_NOT_AVAILABLE, _SIGN_IN_LOCKS

# One statement takes every key's lock, in the order of the lock ids (not of the keys: two keys
# whose `hashtext` collides share an id, and key order could then cross another attempt's).
# PostgreSQL evaluates a volatile function in the select list after the sort.
_lock_keys = text(
    "SELECT pg_advisory_xact_lock(:space, h) "
    "FROM (SELECT DISTINCT hashtext(k) AS h FROM unnest(CAST(:keys AS text[])) AS k) AS locks "
    "ORDER BY h"
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInTurns:
    """The turns of ``SqliteFailedSignInLog``: one transaction per read-then-write.

    An attempt waits in its process first (``TurnQueue``), then in the database: an
    advisory lock per key on PostgreSQL, ``BEGIN IMMEDIATE`` on SQLite.
    """

    engine: AsyncEngine
    """The database every process of the instance uses."""
    max_concurrent: int = MAX_CONCURRENT_SIGN_IN_TURNS
    """Turns one process runs at once, each holding a connection."""
    turn_timeout: timedelta = SIGN_IN_TURN_TIMEOUT
    """Longest wait for a turn, in the process and then in the database."""
    _queues: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, TurnQueue] = field(
        default_factory=weakref.WeakKeyDictionary, init=False, repr=False
    )
    """One queue per event loop: asyncio's locks bind to the first loop they wait on, and the log
    may outlive a loop (tests, CLI), as the hasher's semaphores do."""

    @asynccontextmanager
    async def _turn(self, keys: Iterable[str]) -> AsyncGenerator[AsyncConnection]:
        """Begin a transaction that holds the turn on ``keys`` until it ends.

        Args:
            keys: What the transaction reads and then writes.

        Yields:
            The connection, in its transaction.

        Raises:
            TurnTimeoutError: The turn did not come within ``turn_timeout``.
        """
        ordered = sorted(set(keys))
        queue = self._queue()
        async with AsyncExitStack() as held:
            try:
                async with asyncio.timeout(self.turn_timeout.total_seconds()):
                    for key in ordered:  # in key order, so two attempts cannot deadlock here
                        await held.enter_async_context(queue.lock(key))
                    await held.enter_async_context(queue.connections)
            except TimeoutError as error:
                raise TurnTimeoutError from error
            async with self.engine.connect() as connection:
                postgres = connection.dialect.name == "postgresql"
                if not postgres:
                    await connection.execution_options(begin_immediate=True)
                async with connection.begin():
                    if postgres:
                        await self._lock(connection, ordered)
                    yield connection

    def _queue(self) -> TurnQueue:
        """Return this event loop's queue, making it on first use.

        Returns:
            The queue.
        """
        loop = asyncio.get_running_loop()
        queue = self._queues.get(loop)
        if queue is None:
            queue = self._queues[loop] = TurnQueue(
                connections=asyncio.Semaphore(self.max_concurrent)
            )
        return queue

    async def _lock(self, connection: AsyncConnection, keys: list[str]) -> None:
        """Take the PostgreSQL advisory lock of every key, waiting at most ``turn_timeout``.

        Args:
            connection: The connection, in the transaction the locks last for.
            keys: The throttle keys.

        Raises:
            TurnTimeoutError: Another process held a lock for longer.
            OperationalError: The database failed for another reason.
        """
        milliseconds = int(self.turn_timeout.total_seconds() * 1000)
        await connection.execute(text(f"SET LOCAL lock_timeout = {milliseconds}"))
        try:
            await connection.execute(_lock_keys, {"space": _SIGN_IN_LOCKS, "keys": keys})
        except OperationalError as error:
            if getattr(error.orig, "sqlstate", None) != _LOCK_NOT_AVAILABLE:
                raise
            raise TurnTimeoutError from error
