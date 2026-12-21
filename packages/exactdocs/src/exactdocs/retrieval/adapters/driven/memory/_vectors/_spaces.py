"""The embedding spaces of the reference vector index, and where its vectors are."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime

from exactdocs.retrieval.adapters.driven.memory._chunks._repository import InMemoryChunkRepository
from exactdocs.retrieval.errors import RetiredEmbeddingSpaceError, UnknownEmbeddingSpaceError
from exactdocs.retrieval.kinds import VectorStoreRequirement
from exactdocs.retrieval.models import (
    ChunkKey,
    ChunkSet,
    EmbeddingSpace,
    EmbeddingSpaceId,
    EmbeddingSpec,
    SpaceState,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryVectorSpaces:
    """What ``InMemoryVectorIndex`` holds: its spaces, and the vectors stored in each."""

    chunks: InMemoryChunkRepository
    """The chunks the vectors belong to."""
    can_search: bool = True
    """Set it False to stand for a store that cannot be loaded."""
    spaces_by_id: dict[EmbeddingSpaceId, EmbeddingSpace] = field(default_factory=dict)
    """Every space, retired ones too."""
    vectors: dict[EmbeddingSpaceId, dict[ChunkKey, tuple[ChunkSet, tuple[float, ...]]]] = field(
        default_factory=dict
    )
    """The vectors of each space that is not retired, with the chunk set each was stored for."""

    def requirement(self) -> VectorStoreRequirement:
        """Name what the store needs: nothing outside this process.

        Returns:
            ``memory``.
        """
        return VectorStoreRequirement.MEMORY

    async def available(self) -> bool:
        """Say whether searches can run.

        Returns:
            ``can_search``.
        """
        return self.can_search

    async def spaces(self) -> Sequence[EmbeddingSpace]:
        """List every space, oldest first.

        Returns:
            The spaces.
        """
        return [self.spaces_by_id[i] for i in sorted(self.spaces_by_id)]

    async def create_space(self, spec: EmbeddingSpec, at: datetime) -> EmbeddingSpace:
        """Create an empty ``building`` space with the next ID.

        Args:
            spec: The model and format of its vectors.
            at: When it is created.

        Returns:
            The new space.
        """
        space = EmbeddingSpace(
            id=EmbeddingSpaceId(max(self.spaces_by_id, default=0) + 1),
            spec=spec,
            state=SpaceState.BUILDING,
            created_at=at,
        )
        self.spaces_by_id[space.id] = space
        self.vectors[space.id] = {}
        return space

    async def activate_space(self, space_id: EmbeddingSpaceId, at: datetime) -> EmbeddingSpace:
        """Mark the space active.

        Args:
            space_id: The space.
            at: When; the first activation's time is kept.

        Returns:
            The space now.
        """
        space = self._live(space_id)
        active = replace(space, state=SpaceState.ACTIVE, activated_at=space.activated_at or at)
        self.spaces_by_id[space_id] = active
        return active

    async def retire_space(self, space_id: EmbeddingSpaceId) -> None:
        """Mark the space retired and drop its vectors.

        Args:
            space_id: The space.
        """
        space = self._space(space_id)
        self.spaces_by_id[space_id] = replace(space, state=SpaceState.RETIRED)
        self.vectors.pop(space_id, None)

    def _space(self, space_id: EmbeddingSpaceId) -> EmbeddingSpace:
        """Find the space.

        Args:
            space_id: The space.

        Returns:
            It, in any state.

        Raises:
            UnknownEmbeddingSpaceError: No space has this ID.
        """
        space = self.spaces_by_id.get(space_id)
        if space is None:
            raise UnknownEmbeddingSpaceError(space_id)
        return space

    def _live(self, space_id: EmbeddingSpaceId) -> EmbeddingSpace:
        """Find a space that is not retired.

        Args:
            space_id: The space.

        Returns:
            It.

        Raises:
            RetiredEmbeddingSpaceError: It was retired.
        """
        space = self._space(space_id)
        if space.state is SpaceState.RETIRED:
            raise RetiredEmbeddingSpaceError(space_id)
        return space

    def _owner(self, key: ChunkKey) -> ChunkSet | None:
        """Find the stored chunk set that holds this chunk.

        Args:
            key: The chunk.

        Returns:
            The set, or ``None`` when it is not stored or has no such position.
        """
        chunk_set = self.chunks.chunk_sets.get((key[0], key[1]))
        if chunk_set is None or not 0 <= key[2] < len(chunk_set.chunks):
            return None
        return chunk_set

    def _stored(
        self, space_id: EmbeddingSpaceId
    ) -> dict[ChunkKey, tuple[ChunkSet, tuple[float, ...]]]:
        """Return the space's vectors, forgetting those whose chunk set was collected.

        Args:
            space_id: The space.

        Returns:
            The live vectors (the stored dictionary itself).
        """
        stored = self.vectors[space_id]
        for key in [k for k, (owner, _) in stored.items() if self._owner(k) is not owner]:
            del stored[key]
        return stored
