"""The reference vector index: exact cosine distance in pure Python."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven._cosine import cosine_distance
from exactdocs.retrieval.adapters.driven.memory._vectors._math import chunk_characters, float32
from exactdocs.retrieval.adapters.driven.memory._vectors._spaces import InMemoryVectorSpaces
from exactdocs.retrieval.errors import VectorStoreUnavailableError
from exactdocs.retrieval.models import (
    ChunkKey,
    EmbeddingSpaceId,
    PendingArticle,
    PendingChunks,
    TagFilter,
    VectorCoverage,
    VectorHit,
    checked_vector,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryVectorIndex(InMemoryVectorSpaces):
    """Reference ``ports.driven.VectorIndex``: exact cosine distance in pure Python.

    It reads the chunk rows of the repository it is built on, and each vector remembers the chunk
    set it was stored for, so a vector is forgotten when the repository drops that set (even if
    the same blob is stored again later), as SQLite's foreign key does. Vectors are rounded to
    32-bit floats, as the stores keep them.
    """

    async def upsert(
        self, space_id: EmbeddingSpaceId, vectors: Mapping[ChunkKey, Sequence[float]]
    ) -> int:
        """Store the vectors of chunks that exist; all or nothing.

        Args:
            space_id: The space.
            vectors: The vector of each chunk.

        Returns:
            How many were stored.
        """
        space = self._live(space_id)
        checked = {k: float32(checked_vector(v, space.spec.dimensions)) for k, v in vectors.items()}
        stored = self._stored(space_id)
        kept = {k: (owner, v) for k, v in checked.items() if (owner := self._owner(k)) is not None}
        stored.update(kept)
        return len(kept)

    async def delete(self, space_id: EmbeddingSpaceId, keys: Collection[ChunkKey]) -> int:
        """Delete the vectors of these chunks.

        Args:
            space_id: The space.
            keys: The chunks.

        Returns:
            How many were deleted.
        """
        self._live(space_id)
        stored = self._stored(space_id)
        return sum(stored.pop(k, None) is not None for k in set(keys))

    async def stored(
        self, space_id: EmbeddingSpaceId, keys: Collection[ChunkKey]
    ) -> Mapping[ChunkKey, tuple[float, ...]]:
        """Return the stored vectors of these chunks.

        Args:
            space_id: The space.
            keys: The chunks.

        Returns:
            Each vector found, by chunk.
        """
        self._live(space_id)
        stored = self._stored(space_id)
        return {k: stored[k][1] for k in set(keys) if k in stored}

    async def nearest(
        self,
        space_id: EmbeddingSpaceId,
        manifest_id: str,
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[VectorHit]:
        """Compare the query with every vector of the manifest's chunks.

        Args:
            space_id: The space.
            manifest_id: The manifest.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest chunks, nearest first, ties by chunk ID.

        Raises:
            VectorStoreUnavailableError: ``can_search`` is False.
        """
        space = self._live(space_id)
        wanted = float32(checked_vector(query, space.spec.dimensions))
        if not self.can_search:
            raise VectorStoreUnavailableError
        stored = self._stored(space_id)
        hits = [
            VectorHit(chunk_id=row.chunk_id, distance=cosine_distance(wanted, vector))
            for row in self.chunks.rows.get(manifest_id, {}).values()
            if tag_filter.keeps(row.tags)
            and (entry := stored.get((*row.chunk_set, row.position))) is not None
            and (vector := entry[1])
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id))
        return hits[:limit]

    async def coverage(self, space_id: EmbeddingSpaceId, manifest_id: str) -> VectorCoverage:
        """Count the manifest's chunks and those with a vector.

        Args:
            space_id: The space.
            manifest_id: The manifest.

        Returns:
            The counts.
        """
        self._live(space_id)
        stored = self._stored(space_id)
        rows = self.chunks.rows.get(manifest_id, {}).values()
        embedded = sum((*r.chunk_set, r.position) in stored for r in rows)
        return VectorCoverage(chunks=len(rows), embedded=embedded)

    async def coverage_many(
        self, space_id: EmbeddingSpaceId, manifest_ids: Collection[str]
    ) -> dict[str, VectorCoverage]:
        """Count each manifest's chunks and those with a vector.

        Args:
            space_id: The space.
            manifest_ids: The manifests.

        Returns:
            The counts per manifest that has chunks.
        """
        found = {m: await self.coverage(space_id, m) for m in manifest_ids}
        return {m: c for m, c in found.items() if c.chunks}

    async def missing(
        self, space_id: EmbeddingSpaceId, manifest_id: str, limit: int
    ) -> Sequence[ChunkKey]:
        """Return chunk keys of the manifest without a vector, sorted.

        Args:
            space_id: The space.
            manifest_id: The manifest.
            limit: How many at most.

        Returns:
            The keys.
        """
        self._live(space_id)
        stored = self._stored(space_id)
        keys = {(*r.chunk_set, r.position) for r in self.chunks.rows.get(manifest_id, {}).values()}
        return sorted(k for k in keys if k not in stored)[:limit]

    async def count_missing(self, space_id: EmbeddingSpaceId, manifest_id: str) -> int:
        """Count the manifest's chunks without a vector, each once.

        Args:
            space_id: The space.
            manifest_id: The manifest.

        Returns:
            The count.
        """
        self._live(space_id)
        stored = self._stored(space_id)
        rows = self.chunks.rows.get(manifest_id, {}).values()
        return len({(*r.chunk_set, r.position) for r in rows} - stored.keys())

    async def pending(
        self, space_id: EmbeddingSpaceId | None, manifest_ids: Collection[str]
    ) -> PendingChunks:
        """Count the distinct chunks of these manifests without a vector in the space.

        Args:
            space_id: The space; ``None`` counts every chunk.
            manifest_ids: The manifests.

        Returns:
            The chunks and their characters.
        """
        stored: Mapping[ChunkKey, object] = {}
        if space_id is not None:
            self._live(space_id)
            stored = self._stored(space_id)
        first: dict[ChunkKey, tuple[str, str]] = {}
        for manifest_id in sorted(set(manifest_ids)):
            for row in self.chunks.rows.get(manifest_id, {}).values():
                key: ChunkKey = (row.chunk_set[0], row.chunk_set[1], row.position)
                where = (manifest_id, row.article_path)
                if key not in stored and (key not in first or where < first[key]):
                    first[key] = where
        characters = sum(
            chunk_characters(self.chunks.chunk_sets[k[0], k[1]].chunks[k[2]]) for k in first
        )
        articles = Counter(first.values())
        return PendingChunks(
            chunks=len(first),
            characters=characters,
            articles=tuple(
                PendingArticle(manifest_id=m, article_path=p, chunks=n)
                for (m, p), n in sorted(articles.items())
            ),
        )
