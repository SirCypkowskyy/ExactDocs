"""The clients of one backend: made when it opens, shared by its indexes, released at the end."""

from collections.abc import Awaitable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from azure.core.exceptions import AzureError
from azure.core.pipeline.transport import AsyncHttpTransport
from azure.search.documents.aio import SearchClient
from azure.search.documents.indexes.aio import SearchIndexClient

from exactdocs.retrieval.adapters.driven.azure_search_index._errors import (
    failure_reason,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.adapters.driven.azure_search_index._service._connection import Connection
from exactdocs.retrieval.adapters.driven.azure_search_index._service._credentials import (
    Credential,
    ThreadedCredential,
)
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_BACKEND,
    AZURE_SEARCH_RETRIES,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its clients
class ServiceClients:
    """The clients of ``Service``, and how a call to them fails."""

    connection: Connection
    """How to reach the service."""
    name: str = AZURE_SEARCH_BACKEND
    """The registered name, for messages."""
    _indexes: SearchIndexClient | None = field(default=None, init=False)
    """The index client, from ``open`` to ``close``."""
    _credential: Credential | None = field(default=None, init=False, repr=False)
    """The credential, from ``open`` to ``close``."""
    _transport: AsyncHttpTransport | None = field(default=None, init=False, repr=False)
    """The HTTP transport every client shares."""
    _clients: dict[str, SearchClient] = field(default_factory=dict, init=False)
    """One document client per index used."""
    _ready: set[str] = field(default_factory=set, init=False)
    """The indexes this process made sure exist with ExactDocs' schema."""

    def open(self) -> None:
        """Make the credential, the transport and the index client (no request yet)."""
        connection = self.connection
        self._credential = connection.credential()
        self._transport = connection.transport()
        self._indexes = SearchIndexClient(
            connection.endpoint, self._credential, **self._client_options()
        )

    async def close(self) -> None:
        """Release the clients, the credential and the transport."""
        clients = [*self._clients.values(), *([self._indexes] if self._indexes else [])]
        self._clients.clear()
        self._ready.clear()
        self._indexes = None
        for client in clients:
            await client.close()
        credential, self._credential = self._credential, None
        if isinstance(credential, ThreadedCredential):
            await credential.close()
        transport, self._transport = self._transport, None
        if transport is not None:
            await transport.__aexit__(None, None, None)  # its close is sync on some transports

    def _client_options(self) -> Document:
        """Return the keywords every client is made with.

        Returns:
            The shared transport, the retries, and the audience when one is set.
        """
        options: Document = {"transport": self._transport, "retry_total": AZURE_SEARCH_RETRIES}
        if self.connection.proxy is not None:
            # Keyed by the service's origin: nothing else this pipeline reaches uses it.
            options["proxies"] = {_origin(self.connection.endpoint): self.connection.proxy}
        if self.connection.audience:
            options["audience"] = self.connection.audience
        return options

    @property
    def indexes(self) -> SearchIndexClient:
        """The index client.

        Raises:
            IndexBackendUnavailableError: The backend was not opened.
        """
        if self._indexes is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        return self._indexes

    def documents(self, index: str) -> SearchClient:
        """Return the document client of an index.

        Args:
            index: The index.

        Returns:
            Its client, made on first use.

        Raises:
            IndexBackendUnavailableError: The backend was not opened.
        """
        if self._credential is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        client = self._clients.get(index)
        if client is None:
            client = SearchClient(
                endpoint=self.connection.endpoint,
                index_name=index,
                credential=self._credential,
                **self._client_options(),
            )
            self._clients[index] = client
        return client

    async def call[T](self, call: Awaitable[T]) -> T:
        """Await a client call, turning its failures into the port's error.

        Args:
            call: The call.

        Returns:
            Its result.

        Raises:
            IndexBackendUnavailableError: The service did not answer or refused it.
        """
        try:
            return await call
        except AzureError as error:
            reason = failure_reason(error, self.connection.hidden)
            raise IndexBackendUnavailableError(self.name, reason) from error


def _origin(url: str) -> str:
    """The ``scheme://host[:port]`` of a URL, the key of a per-host proxy in ``requests``.

    Args:
        url: The URL.

    Returns:
        Its origin.
    """
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"
