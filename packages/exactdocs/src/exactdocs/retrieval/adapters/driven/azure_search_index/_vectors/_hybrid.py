"""The vector backends that rank natively: hybrid, and hybrid with the semantic ranker."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.azure_search_index._vectors._backend import (
    AzureVectorBackend,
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
    NativeRanking,
    TagFilter,
    TextQuery,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AzureHybridVectorBackend:
    """``AzureVectorBackend`` with ``NativeHybrid``: its spaces' documents carry the words."""

    vectors: AzureVectorBackend
    """The vector backend (``words`` on)."""

    @property
    def name(self) -> str:
        """The registered name (``azure_search``)."""
        return self.vectors.name

    async def open(self) -> None:
        """Connect and check the service answers."""
        await self.vectors.open()

    async def close(self) -> None:
        """Release the clients."""
        await self.vectors.close()

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' documents, words included.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        await self.vectors.put(space, manifest, entries)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        await self.vectors.remove(space_id, manifest_id, chunk_ids)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' documents in every space.

        Args:
            manifest_ids: The versions.
        """
        await self.vectors.delete(manifest_ids)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a space's index.

        Args:
            space_id: The space.
        """
        await self.vectors.drop_space(space_id)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space's index holds.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self.vectors.held(space_id, library)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Find the versions' nearest vectors.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first.
        """
        return await self.vectors.nearest(space, manifest_ids, query, tag_filter, limit)

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' documents with one Azure hybrid query.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The hits, best first.
        """
        return await self.vectors.hybrid_search(
            space, manifest_ids, query, vector, tag_filter, limit
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AzureSemanticVectorBackend(AzureHybridVectorBackend):
    """``AzureHybridVectorBackend`` with ``NativeRerank``: Azure's semantic ranker reranks (#473).

    Built when ``semantic_configuration`` names a semantic configuration (``vectors.semantic``).
    """

    async def hybrid_reranked(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> NativeRanking:
        """Rank with one Azure hybrid query reranked by the semantic ranker.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The hits, the reranked ones first, and how many were reranked.
        """
        return await self.vectors.semantic_search(
            space, manifest_ids, query, vector, tag_filter, limit
        )
