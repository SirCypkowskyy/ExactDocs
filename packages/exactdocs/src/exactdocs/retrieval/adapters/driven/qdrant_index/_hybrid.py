"""The vector backend whose searches fuse words and vectors in Qdrant."""

from collections.abc import Sequence
from dataclasses import dataclass

from qdrant_client import models

from exactdocs.retrieval.adapters.driven.qdrant_index._points import query_words
from exactdocs.retrieval.adapters.driven.qdrant_index._queries import search_filter
from exactdocs.retrieval.adapters.driven.qdrant_index._vectors import QdrantVectorBackend
from exactdocs.retrieval.constants._modes import RRF_DEPTH, RRF_K
from exactdocs.retrieval.constants._vector_databases import (
    QDRANT_DENSE_VECTOR,
    QDRANT_SPARSE_VECTOR,
)
from exactdocs.retrieval.models import BackendHit, ChunkId, EmbeddingSpace, TagFilter, TextQuery


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class QdrantHybridVectorBackend(QdrantVectorBackend):
    """Implements ``VectorBackend`` and ``NativeHybrid``: words and vectors fused by Qdrant.

    The ``hybrid`` option: every point also carries its words as a BM25-weighted sparse vector
    (with the IDF Qdrant computes), and ``hybrid`` is one Qdrant query whose dense and sparse
    prefetches, both filtered to the versions and tags, are fused with reciprocal rank fusion.
    """

    hybrid_words: bool = True
    """Write each point's sparse vector of words: what the sparse prefetch ranks."""

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Fuse the versions' sparse (words) and dense (vector) rankings in one Qdrant query.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms (a query without terms ranks by its vector alone).
            vector: The query's vector.
            tag_filter: Which chunks may be returned; applied in both prefetches.
            limit: The most hits.

        Returns:
            The fused hits, best first.
        """
        if not manifest_ids or limit < 1:
            return []
        where = search_filter(manifest_ids, tag_filter)
        depth = max(limit, RRF_DEPTH)
        prefetch = [
            models.Prefetch(
                query=[float(v) for v in vector],
                using=QDRANT_DENSE_VECTOR,
                filter=where,
                limit=depth,
            )
        ]
        if query.terms:
            prefetch.append(
                models.Prefetch(
                    query=query_words(query.terms),
                    using=QDRANT_SPARSE_VECTOR,
                    filter=where,
                    limit=depth,
                )
            )
        found = await self._points(
            self._name(space.id),
            lambda client, collection: client.query_points(
                collection,
                prefetch=prefetch,
                query=models.RrfQuery(rrf=models.Rrf(k=RRF_K)),
                query_filter=where,
                limit=limit,
                with_payload=["manifest_id", "chunk_id"],
            ),
        )
        wanted = set(manifest_ids)
        return [
            BackendHit(
                manifest_id=str(payload["manifest_id"]),
                chunk_id=ChunkId(str(payload["chunk_id"])),
                score=point.score,
            )
            for point in found
            if (payload := point.payload or {}).get("manifest_id") in wanted
        ]
