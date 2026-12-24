"""The vector backend that also answers hybrid searches, with ``FT.HYBRID``."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.redis_index._hashes import vector_bytes
from exactdocs.retrieval.adapters.driven.redis_index._queries import any_word, version_filter
from exactdocs.retrieval.adapters.driven.redis_index._replies import reply_rows
from exactdocs.retrieval.adapters.driven.redis_index._vectors import RedisVectorBackend
from exactdocs.retrieval.constants._modes import RRF_DEPTH, RRF_K
from exactdocs.retrieval.constants._search_servers import REDIS_SCORER
from exactdocs.retrieval.models import BackendHit, ChunkId, EmbeddingSpace, TagFilter, TextQuery


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class RedisHybridVectorBackend(RedisVectorBackend):
    """Implements ``VectorBackend`` and ``NativeHybrid``: words and vectors fused by Redis.

    The ``hybrid`` option: each hash also carries its words (the same weighted ``TEXT`` fields
    as the search index), and ``hybrid`` is one ``FT.HYBRID`` query whose text search (BM25)
    and vector search, both filtered to the versions and tags, Redis fuses with reciprocal rank
    fusion.
    """

    hybrid_words: bool = True
    """Write each hash's words, and check at ``open()`` that the server has ``FT.HYBRID``."""

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Fuse the versions' word (BM25) and vector rankings in one ``FT.HYBRID`` query.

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
        if not query.terms:  # nothing to rank by words: the vector's ranking, with RRF scores
            near = await self._knn(space, manifest_ids, vector, tag_filter, limit)
            return [
                BackendHit(
                    manifest_id=row["manifest_id"],
                    chunk_id=ChunkId(row["chunk_id"]),
                    score=1.0 / (RRF_K + rank),
                )
                for rank, row in enumerate(near, start=1)
            ]
        where = version_filter(manifest_ids, tag_filter)
        depth = max(limit, RRF_DEPTH)
        words = ["SEARCH", f"{where} {any_word(query.terms)}", "SCORER", REDIS_SCORER]
        near = ["VSIM", "@vector", "$vector", "KNN", 2, "K", depth, "FILTER", where]
        fused = ["COMBINE", "RRF", 4, "CONSTANT", RRF_K, "WINDOW", depth]
        shown = ["LOAD", 3, "@manifest_id", "@chunk_id", "@__score", "LIMIT", 0, limit]
        params = ["PARAMS", 2, "vector", vector_bytes(vector), "TIMEOUT", self.timeout_ms]
        reply = await self._query(
            "FT.HYBRID", self._index(space.id), *words, *near, *fused, *shown, *params
        )
        wanted = set(manifest_ids)
        hits = [
            BackendHit(
                manifest_id=row["manifest_id"],
                chunk_id=ChunkId(row["chunk_id"]),
                score=float(row["__score"]),
            )
            for row in reply_rows(reply)
            if row.get("manifest_id") in wanted
        ]
        hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
        return hits
