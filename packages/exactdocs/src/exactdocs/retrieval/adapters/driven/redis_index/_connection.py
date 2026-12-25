"""The client, and the indexes made and searched through it."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field

from redis.asyncio import Redis
from redis.exceptions import NoPermissionError, RedisError, ResponseError

from exactdocs.retrieval.adapters.driven.redis_index._queries import any_of
from exactdocs.retrieval.adapters.driven.redis_index._replies import (
    failure_reason,
    index_missing,
    reply_items,
    reply_rows,
    reply_text,
    reply_value,
    timed_out,
)
from exactdocs.retrieval.constants._search_servers import (
    REDIS_BACKEND,
    REDIS_DEFAULT_PREFIX,
    REDIS_DEFAULT_TIMEOUT_SECONDS,
    REDIS_DELETE_BATCH,
    REDIS_INDEXING_POLL_SECONDS,
    REDIS_WRITE_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import HeldVersion

type Connect = Callable[[], Redis]
"""Makes a new client; called by each ``open()`` (a client is bound to the event loop it ran in)."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class RedisIndex:
    """What both backends share: the client, and the indexes known to exist in this process."""

    connect: Connect
    """Makes the client ``open()`` uses until ``close()``."""
    prefix: str = REDIS_DEFAULT_PREFIX
    """Names this instance's indexes and keys: ``<prefix>:search``, ``<prefix>:space<id>``."""
    timeout_ms: int = REDIS_DEFAULT_TIMEOUT_SECONDS * 1000
    """Each query's ``TIMEOUT``."""
    hybrid_words: bool = False
    """Write each vector's words too, and check at ``open()`` that ``FT.HYBRID`` is there."""
    name: str = REDIS_BACKEND
    """The registered name."""
    _client: Redis | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _ready: set[str] = field(default_factory=set, init=False, repr=False)
    """The indexes known to exist (with the right schema), in this process."""
    _setting_up: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    """Lets one task create an index at a time."""

    async def open(self) -> None:
        """Connect and check that Redis answers, with the Query Engine (and ``FT.HYBRID``).

        Raises:
            IndexBackendUnavailableError: It cannot be reached, refused the credentials, or has
                no Query Engine (or no ``FT.HYBRID`` while ``hybrid`` is on).
        """
        await self.close()
        self._client = self.connect()
        self._ready.clear()
        await self._call(self._client.ping())
        try:
            await self._client.execute_command("FT._LIST")
        except ResponseError as error:
            reason = failure_reason(error)
            if "unknown command" in reason.lower():
                reason = "the server has no Query Engine (FT.* commands): use Redis 8 or later"
            raise IndexBackendUnavailableError(self.name, reason) from error
        except (RedisError, OSError) as error:
            raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error
        if self.hybrid_words:
            await self._check_hybrid()

    async def _check_hybrid(self) -> None:
        """Check the server has ``FT.HYBRID`` (Redis 8.4 or later), for the ``hybrid`` option.

        A user not allowed to run ``COMMAND INFO`` is not refused: the first hybrid search tells.

        Raises:
            IndexBackendUnavailableError: The server does not know ``FT.HYBRID``.
        """
        try:
            found = await self._open().execute_command("COMMAND", "INFO", "FT.HYBRID")
        except NoPermissionError:
            return
        except (RedisError, OSError) as error:
            raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error
        known = list(found.values()) if isinstance(found, Mapping) else reply_items(found)
        if not any(known):
            reason = "the server has no FT.HYBRID (Redis 8.4 or later): set hybrid = false"
            raise IndexBackendUnavailableError(self.name, reason)

    async def close(self) -> None:
        """Close the client, if open."""
        client, self._client = self._client, None
        if client is not None:
            await client.aclose()

    def _open(self) -> Redis:
        """Return the open client.

        Returns:
            The client.

        Raises:
            IndexBackendUnavailableError: ``open()`` was not called, or ``close()`` was.
        """
        if self._client is None:
            raise IndexBackendUnavailableError(self.name, "not open")
        return self._client

    async def _call[T](self, call: Awaitable[T]) -> T:
        """Await a client call, turning a transport or server failure into the domain's error.

        Args:
            call: The call.

        Returns:
            Its answer.

        Raises:
            IndexBackendUnavailableError: Redis did not answer, or refused the command.
        """
        try:
            return await call
        except (RedisError, OSError) as error:
            raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error

    async def _query(self, command: str, index: str, *args: object) -> object | None:
        """Run a command on an index; ``None`` when the index does not exist.

        Args:
            command: ``FT.SEARCH``, ``FT.AGGREGATE``...
            index: The index.
            *args: The rest of the command.

        Returns:
            The reply, or ``None`` for a missing index.

        Raises:
            IndexBackendUnavailableError: Redis did not answer, refused the command, or ran out
                of time (rather than answer with part of the results).
        """
        try:
            reply = await self._open().execute_command(command, index, *args)
        except ResponseError as error:
            if index_missing(error):
                self._ready.discard(index)
                return None
            raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error
        except (RedisError, OSError) as error:
            raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error
        if timed_out(reply):
            raise IndexBackendUnavailableError(self.name, f"a query on {index!r} timed out")
        return reply

    def _limits(self) -> list[object]:
        """Return the arguments every query ends with: its ``TIMEOUT`` and ``DIALECT 2``.

        Returns:
            The arguments.
        """
        return ["TIMEOUT", self.timeout_ms, "DIALECT", 2]

    async def _ensure(
        self, index: str, schema: Sequence[object], check: Callable[[object], None]
    ) -> None:
        """Create an index with ``FT.CREATE`` when it is missing, and check one that exists.

        Args:
            index: The index (its keys are those starting with ``<index>:``).
            schema: The ``SCHEMA`` arguments.
            check: Raises ``IndexBackendUnavailableError`` when an existing index cannot be
                used (given ``FT.INFO``'s reply).
        """
        if index in self._ready:
            return
        async with self._setting_up:
            if index in self._ready:
                return
            info = await self._query("FT.INFO", index)
            if info is None:
                await self._create(index, schema)
            else:
                check(info)
            await self._indexed(index)
            self._ready.add(index)

    async def _indexed(self, index: str) -> None:
        """Wait (up to the timeout) for an index's first scan of the keys already there.

        Writing while ``FT.CREATE``'s scan runs can index a hash twice, and the second copy's
        ghost then counts in the term statistics (BM25's IDF) until the garbage collector runs.

        Args:
            index: The index.
        """
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout_ms / 1000
        while loop.time() < deadline:
            info = await self._query("FT.INFO", index)
            if info is None or reply_text(reply_value(info, "indexing")) in {"0", "None"}:
                return
            await asyncio.sleep(REDIS_INDEXING_POLL_SECONDS)

    async def _create(self, index: str, schema: Sequence[object]) -> None:
        """Run ``FT.CREATE`` (one another process created meanwhile is fine).

        Every word is indexed (no stop words), without its positions (``NOOFFSETS``: nothing
        here matches phrases or highlights; ExactDocs makes its snippets from the database).

        Args:
            index: The index.
            schema: The ``SCHEMA`` arguments.

        Raises:
            IndexBackendUnavailableError: Redis did not create it.
        """
        definition = ["ON", "HASH", "PREFIX", 1, f"{index}:", "NOOFFSETS", "STOPWORDS", 0]
        definition.append("SCHEMA")
        try:
            await self._open().execute_command("FT.CREATE", index, *definition, *schema)
        except ResponseError as error:
            if "already exists" not in str(error).lower():
                raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error
        except (RedisError, OSError) as error:
            raise IndexBackendUnavailableError(self.name, failure_reason(error)) from error

    async def _write(self, hashes: Sequence[tuple[str, dict[str, str | bytes]]]) -> None:
        """Replace hashes, a transaction per batch (``DEL`` then ``HSET``: no field lingers).

        Args:
            hashes: Each hash's key and fields.
        """
        client = self._open()
        for start in range(0, len(hashes), REDIS_WRITE_BATCH):
            pipe = client.pipeline(transaction=True)
            for key, fields in hashes[start : start + REDIS_WRITE_BATCH]:
                pipe.delete(key)
                pipe.hset(key, items=[part for pair in fields.items() for part in pair])
            await self._call(pipe.execute())

    async def _delete_where(self, index: str, query: str) -> None:
        """Unlink every hash of an index that a query matches, a batch at a time.

        Args:
            index: The index.
            query: The filter.
        """
        while True:
            batch = ["NOCONTENT", "LIMIT", 0, REDIS_DELETE_BATCH]
            reply = await self._query("FT.SEARCH", index, query, *batch, *self._limits())
            keys = [row["id"] for row in reply_rows(reply)]
            if not keys:
                return
            await self._call(self._open().unlink(*keys))

    async def _held(self, index: str, library: str | None) -> list[HeldVersion]:
        """Count an index's hashes per version.

        Args:
            index: The index.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID; empty for a missing index.
        """
        where = "*" if library is None else any_of("library", [library])
        group = ["GROUPBY", 2, "@manifest_id", "@library", "REDUCE", "COUNT", 0, "AS", "n"]
        reply = await self._query("FT.AGGREGATE", index, where, *group, *self._limits())
        held = [
            HeldVersion(manifest_id=row["manifest_id"], library=row["library"], entries=n)
            for row in reply_rows(reply)
            if (n := int(row.get("n", 0)))
        ]
        return sorted(held, key=lambda h: h.manifest_id)
