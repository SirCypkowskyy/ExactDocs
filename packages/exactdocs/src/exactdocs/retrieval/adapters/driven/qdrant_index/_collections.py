"""The spaces' collections: made when missing, named, remembered and dropped."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field

from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from exactdocs.retrieval.adapters.driven.qdrant_index._errors import reason_for
from exactdocs.retrieval.adapters.driven.qdrant_index._queries import distance_of
from exactdocs.retrieval.constants._vector_databases import (
    QDRANT_BACKEND,
    QDRANT_DEFAULT_COLLECTION,
    QDRANT_DENSE_VECTOR,
    QDRANT_INDEXED_FIELDS,
    QDRANT_SPACE_SUFFIX,
    QDRANT_SPARSE_VECTOR,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import EmbeddingSpace, EmbeddingSpaceId

type Connect = Callable[[], AsyncQdrantClient]
"""Makes a new client; called by each ``open()`` (a client is bound to the event loop it ran in)."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class QdrantCollections:
    """The connection of ``QdrantVectorBackend`` and the collection of each space."""

    connect: Connect
    """Makes the client ``open()`` uses until ``close()``."""
    collection: str = QDRANT_DEFAULT_COLLECTION
    """The prefix of every collection: a space's is ``<collection>_space<id>``."""
    hybrid_words: bool = False
    """Write each point's sparse vector of words too (native hybrid search)."""
    on_disk: bool = False
    """Keep the dense vectors on disk (memory-mapped) instead of in memory."""
    quantization: bool = False
    """Quantise the dense vectors to int8 (scalar), kept in memory, for a smaller footprint."""
    name: str = QDRANT_BACKEND
    """The registered name."""
    _client: AsyncQdrantClient | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _known: set[str] = field(default_factory=set, init=False, repr=False)
    """The collections seen to exist, in this process (forgotten when one answers 404)."""
    _ready: set[str] = field(default_factory=set, init=False, repr=False)
    """The collections known to exist with their payload indexes, in this process."""
    _setting_up: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    """Lets one task create a collection at a time."""

    async def open(self) -> None:
        """Connect and check that Qdrant answers (and takes the API key, if one is set).

        ``IndexBackendUnavailableError`` when it cannot be reached, or refused the key.
        """
        await self.close()
        self._client = self.connect()
        self._known.clear()
        self._ready.clear()
        await self._call(self._client.get_collections())

    async def close(self) -> None:
        """Close the client, if open."""
        client, self._client = self._client, None
        if client is not None:
            await client.close()

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a space's collection; nothing happens for an unknown space.

        Args:
            space_id: The space.
        """
        collection = self._name(space_id)
        if await self._exists(collection):
            await self._call(self._open().delete_collection(collection))
        self._forget(collection)

    def _name(self, space_id: EmbeddingSpaceId) -> str:
        """Name a space's collection.

        Args:
            space_id: The space.

        Returns:
            ``<collection>_space<id>``.
        """
        return f"{self.collection}{QDRANT_SPACE_SUFFIX}{space_id}"

    async def _collections(self) -> list[str]:
        """List this instance's collections (those named after the ``collection`` option).

        Returns:
            Their names.
        """
        found = await self._call(self._open().get_collections())
        prefix = f"{self.collection}{QDRANT_SPACE_SUFFIX}"
        return [
            c.name
            for c in found.collections
            if c.name.startswith(prefix) and c.name.removeprefix(prefix).isdigit()
        ]

    async def _exists(self, collection: str) -> bool:
        """Tell whether a collection exists.

        Args:
            collection: Its name.

        Returns:
            True when it does.
        """
        if collection in self._known:
            return True
        if found := await self._call(self._open().collection_exists(collection)):
            self._known.add(collection)
        return found

    def _forget(self, collection: str) -> None:
        """Forget that a collection exists (it was dropped, here or elsewhere).

        Args:
            collection: Its name.
        """
        self._known.discard(collection)
        self._ready.discard(collection)

    async def _collection_for(self, space: EmbeddingSpace) -> str:
        """Create the space's collection and its payload indexes when missing.

        Args:
            space: The space: its dimensions and metric make the dense vector's parameters.

        Returns:
            The collection's name.

        Raises:
            IndexBackendUnavailableError: The collection exists with vectors of other dimensions
                (another instance's, under the same ``collection`` option).
        """
        collection = self._name(space.id)
        if collection in self._ready:
            return collection
        async with self._setting_up:
            if collection in self._ready:
                return collection
            client = self._open()
            if not await self._call(client.collection_exists(collection)):
                await self._create(collection, space)
            info = await self._call(client.get_collection(collection))
            dense = info.config.params.vectors
            size = dense[QDRANT_DENSE_VECTOR].size if isinstance(dense, Mapping) else None
            if size != space.spec.dimensions:
                reason = (
                    f"the collection {collection!r} does not hold {QDRANT_DENSE_VECTOR!r} vectors "
                    f"of {space.spec.dimensions} dimensions: give this instance its own "
                    "`collection`"
                )
                raise IndexBackendUnavailableError(self.name, reason)
            for name in QDRANT_INDEXED_FIELDS:
                if name not in (info.payload_schema or {}):
                    await self._call(
                        client.create_payload_index(
                            collection,
                            field_name=name,
                            field_schema=models.KeywordIndexParams(
                                type=models.KeywordIndexType.KEYWORD,
                                is_tenant=name == "manifest_id" or None,
                            ),
                            wait=True,
                        )
                    )
            self._known.add(collection)
            self._ready.add(collection)
        return collection

    async def _create(self, collection: str, space: EmbeddingSpace) -> None:
        """Create a space's collection: a dense vector of its size, a sparse one for words.

        Args:
            collection: The name.
            space: The space.

        Raises:
            IndexBackendUnavailableError: Qdrant did not create it (one that another process
                created meanwhile is fine).
        """
        quantization = (
            models.ScalarQuantization(
                scalar=models.ScalarQuantizationConfig(type=models.ScalarType.INT8, always_ram=True)
            )
            if self.quantization
            else None
        )
        try:
            await self._open().create_collection(
                collection,
                vectors_config={
                    QDRANT_DENSE_VECTOR: models.VectorParams(
                        size=space.spec.dimensions,
                        distance=distance_of(space.spec.metric),
                        on_disk=self.on_disk or None,
                    )
                },
                sparse_vectors_config={
                    QDRANT_SPARSE_VECTOR: models.SparseVectorParams(modifier=models.Modifier.IDF)
                },
                quantization_config=quantization,
            )
        except UnexpectedResponse as error:
            # Another process may have created it meanwhile (Qdrant refuses a second creation).
            if not await self._call(self._open().collection_exists(collection)):
                raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
        except (ResponseHandlingException, OSError) as error:
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error

    def _open(self) -> AsyncQdrantClient:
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
            IndexBackendUnavailableError: Qdrant did not answer, or answered with an error.
        """
        try:
            return await call
        except (UnexpectedResponse, ResponseHandlingException, OSError) as error:
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
