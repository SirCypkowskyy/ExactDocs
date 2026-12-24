"""The vector backend: exact cosine over dictionaries."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven._cosine import cosine_distance
from exactdocs.retrieval.adapters.driven.memory_index._rows import (
    Entries,
    held_versions,
    term_score,
)
from exactdocs.retrieval.constants._external import MEMORY_BACKEND
from exactdocs.retrieval.errors import IndexBackendUnavailableError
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
    as_float32,
    fuse_across_manifests,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- tests switch it off
class InMemoryVectorBackend:
    """Implements ``ports.driven.VectorBackend`` and ``NativeHybrid``: exact cosine in Python."""

    name: str = MEMORY_BACKEND
    """The registered name."""
    spaces: dict[EmbeddingSpaceId, Entries] = field(default_factory=dict)
    """Every space's entries, by manifest then chunk ID."""
    unavailable: bool = False
    """Set it True to stand for a backend that does not answer."""

    async def open(self) -> None:
        """Check the backend answers (``IndexBackendUnavailableError`` when ``unavailable``)."""
        self._answer()

    async def close(self) -> None:
        """Nothing to release."""

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries in the space (their vectors are the store's float32 ones).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        self._answer()
        held = self.spaces.setdefault(space.id, {}).setdefault(manifest.manifest_id, {})
        held.update({e.chunk_id: e for e in entries if e.vector is not None})

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        self._answer()
        held = self.spaces.get(space_id, {}).get(manifest_id, {})
        for chunk_id in chunk_ids:
            held.pop(chunk_id, None)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries in every space.

        Args:
            manifest_ids: The versions.
        """
        self._answer()
        for entries in self.spaces.values():
            for manifest_id in manifest_ids:
                entries.pop(manifest_id, None)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Forget a space.

        Args:
            space_id: The space.
        """
        self._answer()
        self.spaces.pop(space_id, None)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space holds.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        self._answer()
        return held_versions(self.spaces.get(space_id, {}), library)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Compare the query with every vector of the versions.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        self._answer()
        wanted = as_float32(query)
        entries = self.spaces.get(space.id, {})
        hits = [
            BackendNeighbour(
                manifest_id=m, chunk_id=e.chunk_id, distance=cosine_distance(wanted, e.vector)
            )
            for m in dict.fromkeys(manifest_ids)
            for e in entries.get(m, {}).values()
            if e.vector is not None and tag_filter.keeps(e.tags)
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
        """Fuse a term-count ranking and the vector ranking of the versions' entries (RRF).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The fused hits, best first.
        """
        entries = self.spaces.get(space.id, {})
        words = [
            (m, e.chunk_id, score)
            for m in dict.fromkeys(manifest_ids)
            for e in entries.get(m, {}).values()
            if tag_filter.keeps(e.tags) and (score := term_score(e, query.terms))
        ]
        words.sort(key=lambda w: (-w[2], w[1], w[0]))
        near = await self.nearest(space, manifest_ids, vector, tag_filter, len(words) + limit)
        fused = fuse_across_manifests(
            [(m, c) for m, c, _ in words], [(h.manifest_id, h.chunk_id) for h in near]
        )
        return [
            BackendHit(manifest_id=f.manifest_id, chunk_id=f.chunk_id, score=f.score)
            for f in fused[:limit]
        ]

    def _answer(self) -> None:
        """Fail as an unreachable backend does.

        Raises:
            IndexBackendUnavailableError: ``unavailable`` is set.
        """
        if self.unavailable:
            raise IndexBackendUnavailableError(self.name, "switched off")
