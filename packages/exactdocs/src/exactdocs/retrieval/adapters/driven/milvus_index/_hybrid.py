"""The vector backend whose searches fuse BM25 and vectors in Milvus."""

from collections.abc import Sequence
from dataclasses import dataclass

from pymilvus import AnnSearchRequest, RRFRanker

from exactdocs.retrieval.adapters.driven.milvus_index._queries import search_filter
from exactdocs.retrieval.adapters.driven.milvus_index._vectors import MilvusVectorBackend
from exactdocs.retrieval.constants._modes import RRF_K
from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_HYBRID_DEPTH,
    MILVUS_RETURNED,
    MILVUS_SPARSE_FIELD,
    MILVUS_TIE_MARGIN,
    MILVUS_TOP_K,
    MILVUS_VECTOR_FIELD,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import BackendHit, ChunkId, EmbeddingSpace, TagFilter, TextQuery


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MilvusHybridVectorBackend(MilvusVectorBackend):
    """``MilvusVectorBackend`` with ``NativeHybrid``: BM25 and dense, fused by Milvus' RRF."""

    bm25: bool = True
    """New collections keep the words for BM25."""

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries by BM25 and by the vector, fused by Milvus' RRF ranker.

        Both halves are filtered to the versions (and tags) in Milvus before ranking. A query
        without terms is ranked by its vector alone, with the RRF score of each rank.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The fused hits, best first; ties by chunk ID, then manifest ID.

        Raises:
            IndexBackendUnavailableError: Milvus did not answer, or the collection was created
                without the BM25 field (``hybrid = false``).
        """
        collection = self._space(space.id)
        if not manifest_ids or limit <= 0 or not await self._exists(collection):
            return []
        words = " ".join(query.terms)
        if not words:
            near = await self.nearest(space, manifest_ids, vector, tag_filter, limit)
            return [
                BackendHit(manifest_id=h.manifest_id, chunk_id=h.chunk_id, score=1 / (RRF_K + n))
                for n, h in enumerate(near, start=1)
            ]
        if MILVUS_SPARSE_FIELD not in self._fields.get(collection, frozenset()):
            reason = (
                f"the collection {collection} has no BM25 field (made with hybrid = false): drop "
                "it and run `exactdocs index rebuild`, or set hybrid = false"
            )
            raise IndexBackendUnavailableError(self.name, reason)
        client = self._open()
        where = search_filter(manifest_ids, tag_filter)
        depth = min(MILVUS_TOP_K, max(limit + MILVUS_TIE_MARGIN, MILVUS_HYBRID_DEPTH))
        halves = [
            AnnSearchRequest(
                data=[words],
                anns_field=MILVUS_SPARSE_FIELD,
                param={"metric_type": "BM25"},
                limit=depth,
                expr=where,
            ),
            AnnSearchRequest(
                data=[[float(v) for v in vector]],
                anns_field=MILVUS_VECTOR_FIELD,
                param={"metric_type": "COSINE"},
                limit=depth,
                expr=where,
            ),
        ]
        found = await self._call(
            lambda: client.hybrid_search(
                collection,
                halves,
                ranker=RRFRanker(RRF_K),
                limit=min(MILVUS_TOP_K, limit + MILVUS_TIE_MARGIN),
                output_fields=list(MILVUS_RETURNED),
                timeout=self.timeout,
            )
        )
        wanted = set(manifest_ids)
        hits = [
            BackendHit(
                manifest_id=str(hit["entity"]["manifest_id"]),
                chunk_id=ChunkId(str(hit["entity"]["chunk_id"])),
                score=float(hit["distance"]),
            )
            for hit in (found[0] if found else [])
            if hit["entity"]["manifest_id"] in wanted
        ]
        hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
        return hits[:limit]
