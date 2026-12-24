"""The vector backend: one collection per space."""

import asyncio
import re
from collections import Counter
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from chromadb.api.client import Client
from chromadb.api.models.Collection import Collection as ChromaCollection
from chromadb.errors import NotFoundError

from exactdocs.retrieval.adapters.driven.chroma_index._client import Connect, close_client
from exactdocs.retrieval.adapters.driven.chroma_index._errors import failure_reason
from exactdocs.retrieval.adapters.driven.chroma_index._gone import GoneError
from exactdocs.retrieval.adapters.driven.chroma_index._queries import Where, search_filter
from exactdocs.retrieval.adapters.driven.chroma_index._rows import record_id, record_metadata
from exactdocs.retrieval.adapters.driven.chroma_index._schema import space_name
from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_BACKEND,
    CHROMA_DEFAULT_COLLECTION,
    CHROMA_DEFAULT_TIMEOUT_SECONDS,
    CHROMA_DIMENSIONS_KEY,
    CHROMA_MODEL_KEY,
    CHROMA_READ_PAGE,
    CHROMA_SPACE_SUFFIX,
    CHROMA_TIE_MARGIN,
    CHROMA_WRITE_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class ChromaVectorBackend:
    """Implements ``ports.driven.VectorBackend`` over Chroma: one collection per space."""

    connect: Connect
    """Makes the client ``open()`` uses until ``close()``."""
    collection: str = CHROMA_DEFAULT_COLLECTION
    """The prefix of every collection: a space's is ``<collection>_space<id>``."""
    timeout: float = CHROMA_DEFAULT_TIMEOUT_SECONDS
    """Seconds one call to Chroma may take."""
    secret: str | None = field(default=None, repr=False)
    """The token, only to keep it out of error messages."""
    name: str = CHROMA_BACKEND
    """The registered name."""
    _client: Client | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _batch: int = field(default=CHROMA_WRITE_BATCH, init=False, repr=False)
    """Records per upsert: ``CHROMA_WRITE_BATCH`` or the server's maximum, if smaller."""
    _known: dict[str, ChromaCollection] = field(default_factory=dict, init=False, repr=False)
    """The collections seen to exist (and checked), in this process, by name."""

    async def open(self) -> None:
        """Connect and check that Chroma answers (and takes the token, if one is set).

        ``IndexBackendUnavailableError`` when it cannot be reached, or refused the token.
        """
        await self.close()
        self._client = await self._call(self.connect)
        self._known.clear()
        client = self._client
        self._batch = max(1, min(CHROMA_WRITE_BATCH, await self._call(client.get_max_batch_size)))

    async def close(self) -> None:
        """Release the client, if open."""
        client, self._client = self._client, None
        self._known.clear()
        if client is not None:
            await asyncio.to_thread(close_client, client)

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' records in the space's collection (created when missing).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.

        Raises:
            IndexBackendUnavailableError: Chroma did not take them, or the collection of that
                name is not this space's (other dimensions, or not made by ExactDocs).
        """
        del manifest  # every entry names its manifest
        records = [e for e in entries if e.vector is not None]
        if not records:
            return
        for again in (True, False):
            collection = await self._created(space)
            try:
                for start in range(0, len(records), self._batch):
                    await self._upsert(collection, records[start : start + self._batch])
            except GoneError as error:  # dropped elsewhere since: create it again, once
                self._known.pop(collection.name, None)
                if not again:
                    reason = f"the collection {collection.name!r} disappeared while written"
                    raise IndexBackendUnavailableError(self.name, reason) from error
            else:
                return

    async def _upsert(self, collection: ChromaCollection, batch: Sequence[IndexEntry]) -> None:
        """Write one batch of records: their IDs, vectors and metadata, no text.

        Args:
            collection: The space's collection.
            batch: The entries, each with a vector.
        """
        ids = [record_id(e.manifest_id, e.chunk_id) for e in batch]
        vectors = [[float(v) for v in e.vector or ()] for e in batch]
        metadatas = [record_metadata(e) for e in batch]
        await self._call(
            lambda: collection.upsert(
                ids=ids,
                embeddings=cast("Any", vectors),
                metadatas=cast("Any", metadatas),
            )
        )

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some records of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        if not chunk_ids:
            return
        collection = await self._collection(space_id)
        if collection is None:
            return
        ids = [record_id(manifest_id, c) for c in dict.fromkeys(chunk_ids)]
        try:
            await self._call(lambda: collection.delete(ids=ids))
        except GoneError:
            self._known.pop(collection.name, None)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every record of these versions, in every space's collection.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        where: Where = {"manifest_id": {"$in": sorted(set(manifest_ids))}}
        for name in await self._collection_names():
            collection = await self._collection_named(name)
            if collection is None:
                continue
            try:
                await self._call(lambda c=collection: c.delete(where=cast("Any", where)))
            except GoneError:
                self._known.pop(name, None)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a space's collection; nothing happens for an unknown space.

        Args:
            space_id: The space.
        """
        name = self._name(space_id)
        client = self._open()
        self._known.pop(name, None)
        try:
            await self._call(lambda: client.delete_collection(name))
        except GoneError:
            return

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's records per version (their metadata, read a page at a time).

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID; empty for an unknown space.
        """
        collection = await self._collection(space_id)
        if collection is None:
            return []
        where: Where | None = None if library is None else {"library": library}
        counts: Counter[tuple[str, str]] = Counter()
        offset = 0
        while True:
            try:
                page = await self._call(
                    lambda o=offset: collection.get(
                        where=cast("Any", where),
                        include=cast("Any", ["metadatas"]),
                        limit=CHROMA_READ_PAGE,
                        offset=o,
                    )
                )
            except GoneError:
                self._known.pop(collection.name, None)
                return []
            metadatas = page["metadatas"] or []
            for metadata in metadatas:
                if metadata is not None:
                    counts[str(metadata.get("manifest_id")), str(metadata.get("library"))] += 1
            if len(page["ids"]) < CHROMA_READ_PAGE:
                break
            offset += CHROMA_READ_PAGE
        return [
            HeldVersion(manifest_id=manifest_id, library=held_library, entries=entries)
            for (manifest_id, held_library), entries in sorted(counts.items())
        ]

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Ask Chroma for the versions' records nearest to the query, filtered in Chroma.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries with their cosine distances, nearest first; ties by chunk ID.
        """
        if not manifest_ids or limit < 1:
            return []
        collection = await self._collection(space.id, check=space)
        if collection is None:
            return []
        where = search_filter(manifest_ids, tag_filter)
        vector = [float(v) for v in query]
        try:
            found = await self._call(
                lambda: collection.query(
                    query_embeddings=cast("Any", [vector]),
                    n_results=limit + CHROMA_TIE_MARGIN,
                    where=cast("Any", where),
                    include=cast("Any", ["metadatas", "distances"]),
                )
            )
        except GoneError:
            self._known.pop(collection.name, None)
            return []
        wanted = set(manifest_ids)
        metadatas = (found["metadatas"] or [[]])[0]
        distances = (found["distances"] or [[]])[0]
        hits = [
            BackendNeighbour(
                manifest_id=str(metadata["manifest_id"]),
                chunk_id=ChunkId(str(metadata["chunk_id"])),
                distance=min(2.0, max(0.0, float(distance))),
            )
            for metadata, distance in zip(metadatas, distances, strict=True)
            if metadata is not None and metadata.get("manifest_id") in wanted
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    def _name(self, space_id: EmbeddingSpaceId) -> str:
        """Name a space's collection.

        Args:
            space_id: The space.

        Returns:
            ``<collection>_space<id>``.
        """
        return f"{self.collection}{CHROMA_SPACE_SUFFIX}{space_id}"

    def _open(self) -> Client:
        """Return the open client.

        Returns:
            The client.

        Raises:
            IndexBackendUnavailableError: ``open()`` was not called (or ``close()`` was).
        """
        if self._client is None:
            raise IndexBackendUnavailableError(self.name, "not connected")
        return self._client

    async def _collection(
        self, space_id: EmbeddingSpaceId, *, check: EmbeddingSpace | None = None
    ) -> ChromaCollection | None:
        """Find a space's collection, without creating it.

        Args:
            space_id: The space.
            check: The space, to check the collection against.

        Returns:
            The collection; ``None`` when it does not exist.
        """
        return await self._collection_named(self._name(space_id), check)

    async def _created(self, create: EmbeddingSpace) -> ChromaCollection:
        """Find a space's collection, or create it.

        Args:
            create: The space.

        Returns:
            The collection.
        """
        name = self._name(create.id)
        if (found := self._known.get(name)) is not None:
            return found
        client = self._open()
        metadata = {
            CHROMA_DIMENSIONS_KEY: create.spec.dimensions,
            CHROMA_MODEL_KEY: f"{create.spec.profile_kind}:{create.spec.model}",
        }
        configuration = {"hnsw": {"space": space_name(create.spec.metric)}}
        found = await self._call(
            lambda: client.get_or_create_collection(
                name,
                configuration=cast("Any", configuration),
                metadata=metadata,
                embedding_function=None,
            )
        )
        self._check(found, create)
        self._known[name] = found
        return found

    async def _collection_named(
        self, name: str, check: EmbeddingSpace | None = None
    ) -> ChromaCollection | None:
        """Find a collection by name, without creating it.

        Args:
            name: The collection.
            check: The space, to check it against; otherwise only that ExactDocs made it.

        Returns:
            The collection, or ``None`` when it does not exist.
        """
        found = self._known.get(name)
        if found is None:
            client = self._open()
            try:
                found = await self._call(
                    lambda: client.get_collection(name, embedding_function=None)
                )
            except GoneError:
                return None
        self._check(found, check)
        self._known[name] = found
        return found

    def _check(self, collection: ChromaCollection, space: EmbeddingSpace | None) -> None:
        """Refuse a collection ExactDocs did not make for this space.

        Args:
            collection: The collection of the space's name.
            space: The space, when known: its dimensions and cosine distance must match.

        Raises:
            IndexBackendUnavailableError: It has no or other dimensions, or another distance.
        """
        dimensions = (collection.metadata or {}).get(CHROMA_DIMENSIONS_KEY)
        if dimensions is None:
            reason = (
                f"the collection {collection.name!r} was not made by ExactDocs: give this "
                "instance another `collection` prefix"
            )
            raise IndexBackendUnavailableError(self.name, reason)
        if space is None:
            return
        configuration = collection.configuration_json or {}
        distances = {
            (configuration.get(index) or {}).get("space") for index in ("hnsw", "spann")
        } - {None}
        if dimensions != space.spec.dimensions or (
            distances and space_name(space.spec.metric) not in distances
        ):
            reason = (
                f"the collection {collection.name!r} holds vectors of {dimensions} dimensions "
                f"({', '.join(sorted(map(str, distances))) or 'unknown distance'}), not "
                f"{space.spec.dimensions} ({space_name(space.spec.metric)}): another "
                "instance's? Give this one another `collection` prefix"
            )
            raise IndexBackendUnavailableError(self.name, reason)

    async def _collection_names(self) -> list[str]:
        """List this instance's collections, a page at a time.

        Returns:
            The names of the collections ``<collection>_space<id>`` that ExactDocs made (another
            one of such a name is left alone).
        """
        client = self._open()
        own = re.compile(rf"{re.escape(self.collection + CHROMA_SPACE_SUFFIX)}\d+")
        names: list[str] = []
        offset = 0
        while True:
            page = await self._call(
                lambda o=offset: client.list_collections(limit=CHROMA_READ_PAGE, offset=o)
            )
            names += [
                c.name
                for c in page
                if own.fullmatch(c.name) and CHROMA_DIMENSIONS_KEY in (c.metadata or {})
            ]
            if len(page) < CHROMA_READ_PAGE:
                return names
            offset += CHROMA_READ_PAGE

    async def _call[T](self, work: Callable[[], T]) -> T:
        """Run one client call in a worker thread, within the timeout.

        Args:
            work: The call.

        Returns:
            What it returned.

        Raises:
            GoneError: Chroma answered that the collection does not exist.
            IndexBackendUnavailableError: Chroma did not answer in time, or failed.
        """
        try:
            async with asyncio.timeout(self.timeout):
                return await asyncio.to_thread(work)
        except NotFoundError as error:
            raise GoneError from error
        except TimeoutError as error:
            reason = f"no answer within {self.timeout:g} s"
            raise IndexBackendUnavailableError(self.name, reason) from error
        except IndexBackendUnavailableError:
            raise
        except Exception as error:  # the client raises plain exceptions for transport errors
            raise IndexBackendUnavailableError(
                self.name, failure_reason(error, self.secret)
            ) from error
