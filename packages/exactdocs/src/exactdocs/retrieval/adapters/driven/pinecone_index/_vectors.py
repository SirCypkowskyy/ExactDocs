"""The vector backend: one namespace of an index, written to and searched."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from exactdocs.retrieval.adapters.driven.pinecone_index._errors import answering
from exactdocs.retrieval.adapters.driven.pinecone_index._namespace import PineconeNamespace
from exactdocs.retrieval.adapters.driven.pinecone_index._queries import Filter, tag_conditions
from exactdocs.retrieval.adapters.driven.pinecone_index._rows import (
    Sparse,
    parse_record_id,
    record_id,
    unit_vector,
)
from exactdocs.retrieval.constants._vector_databases import (
    PINECONE_MAX_TOP_K,
    PINECONE_UPSERT_BATCH,
)
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class PineconeVectorBackend(PineconeNamespace):
    """Implements ``ports.driven.VectorBackend`` on one namespace of a Pinecone index."""

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Upsert the entries' vectors, with their version, library, space and tags.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        index = self._open()
        self._check_dimensions(space)
        vectors = [self._record(space, manifest, e) for e in entries if e.vector is not None]
        with answering(self.name):
            for start in range(0, len(vectors), PINECONE_UPSERT_BATCH):
                await index.upsert(
                    vectors=vectors[start : start + PINECONE_UPSERT_BATCH],
                    namespace=self.options.namespace,
                    show_progress=False,
                )

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Ask Pinecone for the versions' vectors nearest to the query, in the space.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit <= 0 or space.spec.dimensions > self._open_dimension():
            return []
        matches = await self._query(
            space.id, manifest_ids, tag_filter, limit, unit_vector(query, self._dimension), None
        )
        hits = [
            BackendNeighbour(manifest_id=m, chunk_id=c, distance=min(2.0, max(0.0, 1.0 - score)))
            for m, c, score in matches
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    def _record(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entry: IndexEntry
    ) -> dict[str, Any]:
        """Make the record Pinecone stores for an entry.

        Args:
            space: The space.
            manifest: The entry's version.
            entry: The entry, with its vector.

        Returns:
            Its ID, unit vector (padded) and metadata.
        """
        metadata: dict[str, Any] = {
            "manifest": manifest.manifest_id,
            "library": manifest.library,
            "space": int(space.id),
        }
        if entry.tags:
            metadata["tags"] = list(entry.tags)
        return {
            "id": record_id(manifest.manifest_id, space.id, entry.chunk_id),
            "values": unit_vector(entry.vector or (), self._dimension),
            "metadata": metadata,
        }

    async def _query(
        self,
        space_id: EmbeddingSpaceId,
        manifest_ids: Sequence[str],
        tag_filter: TagFilter,
        limit: int,
        vector: list[float],
        sparse: Sparse | None,
    ) -> list[tuple[str, ChunkId, float]]:
        """Run one query in the space, filtered to the versions and tags.

        Args:
            space_id: The space.
            manifest_ids: The versions searched.
            tag_filter: Which chunks may be returned.
            limit: How many matches at most.
            vector: The dense query vector (unit length, padded).
            sparse: The sparse query vector, for a hybrid query.

        Returns:
            Each match's manifest ID, chunk ID and score, as Pinecone ranked them.
        """
        index = self._open()
        conditions: list[Filter] = [
            {"space": {"$eq": int(space_id)}},
            {"manifest": {"$in": list(dict.fromkeys(manifest_ids))}},
            *tag_conditions(tag_filter),
        ]
        with answering(self.name):
            response = await index.query(
                top_k=min(limit, PINECONE_MAX_TOP_K),
                vector=vector,
                sparse_vector=sparse,
                namespace=self.options.namespace,
                filter={"$and": conditions},
            )
        wanted = set(manifest_ids)
        found: list[tuple[str, ChunkId, float]] = []
        for match in response.matches:
            parsed = parse_record_id(match.id)
            if parsed is not None and parsed[1] == space_id and parsed[0] in wanted:
                found.append((parsed[0], parsed[2], float(match.score or 0.0)))
        return found
