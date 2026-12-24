"""The vector backend: one collection per space, and Weaviate's own hybrid search."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter, HybridFusion, MetadataQuery

from exactdocs.retrieval.adapters.driven.weaviate_index._collections import WeaviateCollections
from exactdocs.retrieval.adapters.driven.weaviate_index._objects import (
    object_id,
    properties_of,
    ranked_hits,
)
from exactdocs.retrieval.adapters.driven.weaviate_index._queries import (
    boosted,
    distance_of,
    search_filter,
)
from exactdocs.retrieval.constants._search_servers import (
    WEAVIATE_DEFAULT_ALPHA,
    WEAVIATE_RETURNED,
    WEAVIATE_SPACE_SUFFIX,
    WEAVIATE_TIE_MARGIN,
    WEAVIATE_VECTOR_NAME,
)
from exactdocs.retrieval.models import (
    BackendHit,
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class WeaviateVectorBackend(WeaviateCollections):
    """Implements ``ports.driven.VectorBackend`` and ``NativeHybrid`` over Weaviate.

    One collection per space, whose objects carry ExactDocs' vectors and the chunk's words.
    """

    alpha: float = WEAVIATE_DEFAULT_ALPHA
    """How much the vector counts in a hybrid query (0: the words alone, 1: the vector alone)."""
    fusion: HybridFusion = HybridFusion.RELATIVE_SCORE
    """How Weaviate fuses the two rankings of a hybrid query."""

    def _space(self, space_id: EmbeddingSpaceId) -> str:
        """Return a space's collection.

        Args:
            space_id: The space.

        Returns:
            Its collection's name.
        """
        return self._named(f"{WEAVIATE_SPACE_SUFFIX}{space_id}")

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' objects in the space's collection (created when missing).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        del manifest  # every entry names its manifest
        objects = [
            DataObject(
                properties=properties_of(e),
                uuid=object_id(e.manifest_id, e.chunk_id),
                vector={WEAVIATE_VECTOR_NAME: [float(v) for v in e.vector]},
            )
            for e in entries
            if e.vector is not None
        ]
        if not objects:
            return
        collection = self._space(space.id)
        await self._ensure(collection, distance_of(space.spec.metric))
        await self._insert(collection, objects)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some objects of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        collection = self._space(space_id)
        if not chunk_ids or not await self._exists(collection):
            return
        where = Filter.by_id().contains_any([object_id(manifest_id, c) for c in chunk_ids])
        await self._delete(collection, where)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every object of these versions, in every space's collection.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        where = Filter.by_property("manifest_id").contains_any(list(manifest_ids))
        for collection in await self._spaces():
            await self._delete(collection, where)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a space's collection; nothing happens for an unknown space.

        Args:
            space_id: The space.
        """
        collection = self._space(space_id)
        await self._call(self._open().collections.delete(collection))
        self._known.discard(collection)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's objects per version.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held; empty for an unknown space.
        """
        return await self._held(self._space(space_id), library)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Find the versions' objects nearest to the query vector (Weaviate's ``near_vector``).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest objects with their cosine distances, nearest first; ties by chunk ID.
        """
        if not manifest_ids or limit < 1:
            return []
        found = await self._query(
            self._space(space.id),
            lambda handle: handle.query.near_vector(
                [float(v) for v in query],
                filters=search_filter(manifest_ids, tag_filter),
                limit=limit + WEAVIATE_TIE_MARGIN,
                return_metadata=MetadataQuery(distance=True),
                return_properties=list(WEAVIATE_RETURNED),
            ),
            None,
        )
        if found is None:
            return []
        wanted = set(manifest_ids)
        hits = [
            BackendNeighbour(
                manifest_id=str(o.properties["manifest_id"]),
                chunk_id=ChunkId(str(o.properties["chunk_id"])),
                distance=max(0.0, float(o.metadata.distance or 0.0)),
            )
            for o in found.objects
            if o.properties.get("manifest_id") in wanted
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' objects by their words (BM25) and vectors in one hybrid query.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms (a query without terms ranks by its vector alone).
            vector: The query's vector.
            tag_filter: Which chunks may be returned; applied to both halves.
            limit: The most hits.

        Returns:
            The fused hits, best first.
        """
        if not manifest_ids or limit < 1:
            return []
        if not query.terms:
            near = await self.nearest(space, manifest_ids, vector, tag_filter, limit)
            return [
                BackendHit(manifest_id=n.manifest_id, chunk_id=n.chunk_id, score=1.0 - n.distance)
                for n in near
            ]
        found = await self._query(
            self._space(space.id),
            lambda handle: handle.query.hybrid(
                " ".join(query.terms),
                vector=[float(v) for v in vector],
                alpha=self.alpha,
                fusion_type=self.fusion,
                query_properties=boosted(),
                filters=search_filter(manifest_ids, tag_filter),
                limit=limit + WEAVIATE_TIE_MARGIN,
                return_metadata=MetadataQuery(score=True),
                return_properties=list(WEAVIATE_RETURNED),
            ),
            None,
        )
        return [] if found is None else ranked_hits(found.objects, set(manifest_ids), limit)

    async def _spaces(self) -> list[str]:
        """List the spaces' collections this instance's prefix names.

        Returns:
            Their names.
        """
        prefix = self._named(WEAVIATE_SPACE_SUFFIX)
        found = await self._call(self._open().collections.list_all(simple=True))
        return [
            name
            for name in found
            if name.startswith(prefix) and name.removeprefix(prefix).isdigit()
        ]
