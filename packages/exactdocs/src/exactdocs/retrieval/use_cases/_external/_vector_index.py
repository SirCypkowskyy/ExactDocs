"""Vector search on an external backend; the database keeps the vectors."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from exactdocs.retrieval.constants._external import EXTERNAL_HIT_MARGIN
from exactdocs.retrieval.errors import (
    IndexBackendUnavailableError,
    RetiredEmbeddingSpaceError,
    UnknownEmbeddingSpaceError,
    VectorStoreUnavailableError,
)
from exactdocs.retrieval.kinds import VectorStoreRequirement
from exactdocs.retrieval.models import (
    ChunkKey,
    EmbeddingSpace,
    EmbeddingSpaceId,
    EmbeddingSpec,
    PendingChunks,
    SpaceState,
    TagFilter,
    VectorCoverage,
    VectorHit,
    as_float32,
    checked_vector,
)
from exactdocs.retrieval.ports.driven import ChunkRepository, VectorBackend, VectorIndex
from exactdocs.retrieval.use_cases._external._indexes import ExternalIndexes


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalVectorIndex:
    """Implements ``ports.driven.VectorIndex``: the database keeps the vectors, a backend searches.

    Spaces, coverage and what is left to embed are the database store's; every vector it takes
    is copied first to each version holding its chunk, and ``nearest`` asks the backend, keeping
    only chunks the database still has. A backend that does not answer a search is
    ``VectorStoreUnavailableError``: hybrid then answers with BM25 and says why.
    """

    store: VectorIndex
    """The database's vector store: the source of every copy."""
    backend: VectorBackend
    """The external vector backend."""
    chunks: ChunkRepository
    """Tells which chunks of a version still exist."""
    mirror: ExternalIndexes
    """Copies the vectors to the backend."""

    def requirement(self) -> VectorStoreRequirement:
        """Name what the database's store needs to keep vectors.

        Returns:
            The store's requirement.
        """
        return self.store.requirement()

    async def available(self) -> bool:
        """Say whether the database's store can keep the vectors the backend is copied from.

        Returns:
            The store's answer.
        """
        return await self.store.available()

    async def spaces(self) -> Sequence[EmbeddingSpace]:
        """List every space, retired ones too, oldest first.

        Returns:
            The store's spaces.
        """
        return await self.store.spaces()

    async def create_space(self, spec: EmbeddingSpec, at: datetime) -> EmbeddingSpace:
        """Create a space in the store (the backend makes its own on the first copy).

        Args:
            spec: The model and format its vectors will be made with.
            at: When it is created.

        Returns:
            The new space.
        """
        return await self.store.create_space(spec, at)

    async def activate_space(self, space_id: EmbeddingSpaceId, at: datetime) -> EmbeddingSpace:
        """Mark the space active in the store.

        Args:
            space_id: The space.
            at: When it became active.

        Returns:
            The space as it is now.
        """
        return await self.store.activate_space(space_id, at)

    async def retire_space(self, space_id: EmbeddingSpaceId) -> None:
        """Retire the space in the store, then drop the backend's copy.

        Args:
            space_id: The space.
        """
        await self.store.retire_space(space_id)
        await self.mirror.drop_space(space_id)

    async def upsert(
        self, space_id: EmbeddingSpaceId, vectors: Mapping[ChunkKey, Sequence[float]]
    ) -> int:
        """Copy the vectors to every version holding their chunks, then store them.

        Args:
            space_id: The space.
            vectors: The vector of each chunk.

        Returns:
            How many vectors the store took.
        """
        space = await self._live(space_id)
        checked = {
            k: as_float32(checked_vector(v, space.spec.dimensions)) for k, v in vectors.items()
        }
        await self.mirror.copy_vectors(space, checked)
        return await self.store.upsert(space_id, checked)

    async def delete(self, space_id: EmbeddingSpaceId, keys: Collection[ChunkKey]) -> int:
        """Delete the backend's copies of these chunks' vectors, then the stored vectors.

        Args:
            space_id: The space.
            keys: The chunks.

        Returns:
            How many stored vectors were deleted.
        """
        await self._live(space_id)
        await self.mirror.remove_vectors(space_id, keys)
        return await self.store.delete(space_id, keys)

    async def nearest(
        self,
        space_id: EmbeddingSpaceId,
        manifest_id: str,
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[VectorHit]:
        """Ask the backend for the manifest's nearest chunks, keeping those the database has.

        Args:
            space_id: The space.
            manifest_id: The version's manifest.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits to return at most.

        Returns:
            The nearest chunks, nearest first.

        Raises:
            VectorStoreUnavailableError: The backend did not answer.
        """
        space = await self._live(space_id)
        vector = checked_vector(query, space.spec.dimensions)
        try:
            near = await self.backend.nearest(
                space, [manifest_id], vector, tag_filter, limit + EXTERNAL_HIT_MARGIN
            )
        except IndexBackendUnavailableError as error:
            raise VectorStoreUnavailableError(str(error)) from error
        near = [h for h in near if h.manifest_id == manifest_id]
        stored = await self.chunks.get_many(manifest_id, [h.chunk_id for h in near])
        return [
            VectorHit(chunk_id=h.chunk_id, distance=h.distance)
            for h in near
            if h.chunk_id in stored
        ][:limit]

    async def coverage(self, space_id: EmbeddingSpaceId, manifest_id: str) -> VectorCoverage:
        """Count the manifest's chunks and those with a stored vector.

        Args:
            space_id: The space.
            manifest_id: The version's manifest.

        Returns:
            The store's counts.
        """
        return await self.store.coverage(space_id, manifest_id)

    async def coverage_many(
        self, space_id: EmbeddingSpaceId, manifest_ids: Collection[str]
    ) -> Mapping[str, VectorCoverage]:
        """Count, for each manifest, its chunks and those with a stored vector.

        Args:
            space_id: The space.
            manifest_ids: The versions' manifests.

        Returns:
            The store's counts per manifest.
        """
        return await self.store.coverage_many(space_id, manifest_ids)

    async def missing(
        self, space_id: EmbeddingSpaceId, manifest_id: str, limit: int
    ) -> Sequence[ChunkKey]:
        """Return chunks of the manifest the store has no vector for yet.

        Args:
            space_id: The space.
            manifest_id: The version's manifest.
            limit: How many keys at most.

        Returns:
            The store's answer.
        """
        return await self.store.missing(space_id, manifest_id, limit)

    async def count_missing(self, space_id: EmbeddingSpaceId, manifest_id: str) -> int:
        """Count the chunks ``missing`` would return without a limit.

        Args:
            space_id: The space.
            manifest_id: The version's manifest.

        Returns:
            The store's count.
        """
        return await self.store.count_missing(space_id, manifest_id)

    async def pending(
        self, space_id: EmbeddingSpaceId | None, manifest_ids: Collection[str]
    ) -> PendingChunks:
        """Count the stored chunks of these manifests without a vector in the space.

        Args:
            space_id: The space; ``None`` counts every chunk.
            manifest_ids: The manifests.

        Returns:
            The store's counts.
        """
        return await self.store.pending(space_id, manifest_ids)

    async def _live(self, space_id: EmbeddingSpaceId) -> EmbeddingSpace:
        """Read a space that is not retired.

        Args:
            space_id: The space.

        Returns:
            It.

        Raises:
            UnknownEmbeddingSpaceError: No space has this ID.
            RetiredEmbeddingSpaceError: It was retired.
        """
        for space in await self.store.spaces():
            if space.id == space_id:
                if space.state is SpaceState.RETIRED:
                    raise RetiredEmbeddingSpaceError(space_id)
                return space
        raise UnknownEmbeddingSpaceError(space_id)
