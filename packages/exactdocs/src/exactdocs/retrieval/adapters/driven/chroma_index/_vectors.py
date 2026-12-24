"""The vector backend: one collection per space, written to and searched."""

import asyncio
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any, cast

from chromadb.api.models.Collection import Collection as ChromaCollection

from exactdocs.retrieval.adapters.driven.chroma_index._client import close_client
from exactdocs.retrieval.adapters.driven.chroma_index._collections import ChromaCollections
from exactdocs.retrieval.adapters.driven.chroma_index._gone import GoneError
from exactdocs.retrieval.adapters.driven.chroma_index._queries import Where, search_filter
from exactdocs.retrieval.adapters.driven.chroma_index._rows import record_id, record_metadata
from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_READ_PAGE,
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
class ChromaVectorBackend(ChromaCollections):
    """Implements ``ports.driven.VectorBackend`` over Chroma: one collection per space."""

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
