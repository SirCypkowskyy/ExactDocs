"""The connection to Milvus: a server's gRPC channel, or Milvus Lite."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pymilvus import MilvusClient

from exactdocs.retrieval.adapters.driven.milvus_index._client import reason_for, release_lite
from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_BACKEND,
    MILVUS_DEFAULT_COLLECTION,
    MILVUS_DEFAULT_CONSISTENCY,
    MILVUS_DEFAULT_TIMEOUT_SECONDS,
    MILVUS_SERVER_SCHEMES,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs_kernel import OutboundNetwork


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MilvusConnection:
    """The client of ``MilvusVectorBackend``, opened, called in worker threads and closed."""

    uri: str
    """A server's URI (``http(s)://host:port``), or Milvus Lite's absolute ``.db`` path."""
    token: str | None = field(default=None, repr=False)
    """The server's token (``user:password`` or an API key); ``None`` for none."""
    db_name: str | None = None
    """The Milvus database the collections are in; ``None`` for the default one."""
    collection: str = MILVUS_DEFAULT_COLLECTION
    """The prefix of every collection's name."""
    timeout: float = MILVUS_DEFAULT_TIMEOUT_SECONDS
    """Seconds one call may take."""
    consistency_level: str = MILVUS_DEFAULT_CONSISTENCY
    """The consistency new collections are created with."""
    bm25: bool = False
    """New collections keep the words for BM25 (``MilvusHybridVectorBackend`` sets it)."""
    network: OutboundNetwork = field(default_factory=OutboundNetwork, repr=False)
    """The outbound proxy, NO_PROXY and CA bundle a server is reached with (#538)."""
    name: str = MILVUS_BACKEND
    """The registered name."""
    _client: MilvusClient | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _fields: dict[str, frozenset[str]] = field(default_factory=dict, init=False, repr=False)
    """The fields of each collection seen to exist and loaded, in this process."""
    _setting_up: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    """Lets one task create or load a collection at a time."""

    def channel_options(self) -> dict[str, Any]:
        """The gRPC channel's proxy and trust, from the outbound settings (#538).

        gRPC would otherwise read the proxy variables itself: the channel is told the proxy
        explicitly (``grpc.http_proxy``, credentials included), or to use none; a TLS server's
        certificate is checked against the CA bundle when one is set.

        Returns:
            ``MilvusClient`` keywords; none for Milvus Lite.
        """
        if self.local:
            return {}
        proxy = self.network.proxy_for(self.uri)
        options = {"grpc.http_proxy": proxy} if proxy else {"grpc.enable_http_proxy": 0}
        channel: dict[str, Any] = {"grpc_options": options}
        if self.network.ca_bundle is not None and self.uri.startswith("https"):
            channel["server_pem_path"] = self.network.ca_bundle
        return channel

    @property
    def local(self) -> bool:
        """Whether this is Milvus Lite (a local ``.db`` directory) rather than a server."""
        return not self.uri.startswith(MILVUS_SERVER_SCHEMES)

    async def open(self) -> None:
        """Connect and check that Milvus answers (and takes the token)."""
        await self.close()

        def connect() -> MilvusClient:
            """Make the client and ask the server's version (Milvus Lite starts here).

            Returns:
                The connected client.
            """
            if self.local:
                Path(self.uri).parent.mkdir(parents=True, exist_ok=True)
            client = MilvusClient(
                uri=self.uri,
                token=self.token or "",
                db_name=self.db_name or "",
                timeout=self.timeout,
                **self.channel_options(),
            )
            try:
                client.get_server_version(timeout=self.timeout)
            except BaseException:
                client.close()
                raise
            return client

        self._client = await self._call(connect)
        self._fields.clear()

    async def close(self) -> None:
        """Close the client, if open (and stop Milvus Lite's engine for the directory)."""
        client, self._client = self._client, None
        if client is None:
            return
        await asyncio.to_thread(client.close)
        if self.local:
            await asyncio.to_thread(release_lite, self.uri)

    def _open(self) -> MilvusClient:
        """Return the open client.

        Returns:
            The client.

        Raises:
            IndexBackendUnavailableError: ``open()`` was not called, or ``close()`` was.
        """
        if self._client is None:
            raise IndexBackendUnavailableError(self.name, "not open")
        return self._client

    async def _call[T](self, work: Callable[[], T]) -> T:
        """Run one client call in a worker thread, turning any failure into the domain's error.

        Args:
            work: The call.

        Returns:
            What it returned.

        Raises:
            IndexBackendUnavailableError: Milvus did not answer, or answered with an error.
        """
        try:
            return await asyncio.to_thread(work)
        except IndexBackendUnavailableError:
            raise
        except Exception as error:  # the client raises gRPC and plain errors for transport
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
