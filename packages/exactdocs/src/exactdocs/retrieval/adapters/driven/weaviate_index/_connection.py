"""The connection to Weaviate, over REST and gRPC."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import cast

from weaviate import WeaviateAsyncClient
from weaviate.exceptions import WeaviateBaseError

from exactdocs.retrieval.adapters.driven.weaviate_index._errors import quietly, reason_for
from exactdocs.retrieval.constants._search_servers import (
    WEAVIATE_BACKEND,
    WEAVIATE_DEFAULT_COLLECTION,
    WEAVIATE_DEFAULT_TIMEOUT_SECONDS,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError

type Connect = Callable[[], WeaviateAsyncClient]
"""Makes a new client; called by each ``open()`` (a client is bound to the event loop it ran in)."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class WeaviateConnection:
    """The client both Weaviate backends use, opened, called and closed."""

    connect: Connect
    """Makes the client ``open()`` uses until ``close()``."""
    collection: str = WEAVIATE_DEFAULT_COLLECTION
    """The prefix of every collection's name (its first letter upper case, as Weaviate has it)."""
    deadline: float = WEAVIATE_DEFAULT_TIMEOUT_SECONDS
    """Seconds one call may take, the client's own retries included (the ``timeout`` option)."""
    name: str = WEAVIATE_BACKEND
    """The registered name."""
    _client: WeaviateAsyncClient | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _known: set[str] = field(default_factory=set, init=False, repr=False)
    """The collections seen to exist, in this process (forgotten when a query on one fails)."""
    _setting_up: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    """Lets one task create a collection at a time."""

    async def open(self) -> None:
        """Connect and check that Weaviate answers (REST and gRPC), and takes the API key.

        Raises:
            IndexBackendUnavailableError: It cannot be reached, or refused the key.
        """
        await self.close()
        client = self.connect()
        try:
            async with asyncio.timeout(self.deadline):
                await client.connect()  # REST: the server's metadata, with the API key
                # The client's own gRPC health check, which ``skip_init_checks`` (set so that
                # connecting never asks pypi.org for the latest client) leaves out.
                await cast(
                    "Awaitable[None]",
                    client._connection._ping_grpc("async"),  # ruff: ignore[private-member-access]
                )
        except (WeaviateBaseError, OSError, TimeoutError) as error:
            await quietly(client.close())
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
        self._client = client
        self._known.clear()

    async def close(self) -> None:
        """Close the client, if open."""
        client, self._client = self._client, None
        if client is not None:
            await quietly(client.close())

    def _open(self) -> WeaviateAsyncClient:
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
            IndexBackendUnavailableError: Weaviate did not answer, or answered with an error.
        """
        try:
            async with asyncio.timeout(self.deadline):
                return await call
        except (WeaviateBaseError, OSError, TimeoutError) as error:
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
