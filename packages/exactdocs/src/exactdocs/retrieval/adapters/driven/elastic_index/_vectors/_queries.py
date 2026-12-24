"""The naming and the queries of the vector backend: kNN, and hybrid native or fused here."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from http import HTTPMethod, HTTPStatus

from exactdocs.retrieval.adapters.driven.elastic_index._answer import Json
from exactdocs.retrieval.adapters.driven.elastic_index._cluster import Cluster
from exactdocs.retrieval.adapters.driven.elastic_index._requests import (
    distance,
    error_reason,
    filters,
    text_query,
)
from exactdocs.retrieval.constants._modes import RRF_DEPTH, RRF_K
from exactdocs.retrieval.constants._search_servers import (
    ELASTIC_DISTANCE_DECIMALS,
    ELASTIC_MAX_CANDIDATES,
)
from exactdocs.retrieval.kinds import ElasticFlavour
from exactdocs.retrieval.models import (
    BackendHit,
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    TagFilter,
    TextQuery,
    fuse_across_manifests,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class ElasticVectorQueries:
    """What ``ElasticVectorBackend`` asks of a space's index: its name, kNN and hybrid searches."""

    cluster: Cluster
    """The connection and options."""
    native: bool = True
    """Whether the cluster answers the native hybrid query; cleared (and logged) when it refuses
    it, so hybrid fuses the two halves here instead."""

    @property
    def pipeline(self) -> str:
        """OpenSearch's normalisation search pipeline for the hybrid query."""
        return f"{self.cluster.options.index_prefix}-hybrid"

    def index(self, space_id: EmbeddingSpaceId) -> str:
        """Name a space's index.

        Args:
            space_id: The space.

        Returns:
            ``<prefix>-vectors-<space ID>``.
        """
        return f"{self.cluster.options.index_prefix}-vectors-{space_id}"

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Find the versions' nearest entries with a filtered kNN search (HNSW).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit < 1:
            return []
        k = min(limit, ELASTIC_MAX_CANDIDATES)
        body: Json = {
            "size": k,
            "_source": ["manifest_id", "chunk_id"],
            **self._knn(manifest_ids, query, tag_filter, k),
        }
        answer = await self.cluster.send(
            HTTPMethod.POST,
            f"/{self.index(space.id)}/_search",
            body=body,
            allow=(HTTPStatus.NOT_FOUND,),
        )
        hits = [
            BackendNeighbour(
                manifest_id=h["_source"]["manifest_id"],
                chunk_id=ChunkId(h["_source"]["chunk_id"]),
                distance=distance(float(h["_score"])),
            )
            for h in answer.body.get("hits", {}).get("hits", [])
        ]
        hits.sort(
            key=lambda h: (round(h.distance, ELASTIC_DISTANCE_DECIMALS), h.chunk_id, h.manifest_id)
        )
        return hits

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries by BM25 and kNN together, in one native query.

        Elasticsearch fuses them with its RRF retriever, OpenSearch with its hybrid query and
        normalisation pipeline. A cluster that refuses the native query gets both halves asked
        apart and fused here (reciprocal rank fusion).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms (none: the vector alone ranks).
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The hits, best first.
        """
        if not manifest_ids or limit < 1:
            return []
        if not query.terms:
            near = await self.nearest(space, manifest_ids, vector, tag_filter, limit)
            return [
                BackendHit(manifest_id=h.manifest_id, chunk_id=h.chunk_id, score=1 - h.distance)
                for h in near
            ]
        window = min(max(RRF_DEPTH, limit), ELASTIC_MAX_CANDIDATES)
        if self.native:
            found = await self._native(space, manifest_ids, query, vector, tag_filter, window)
            if found is not None:
                return found[:limit]
        return await self._fused(space, manifest_ids, query, vector, tag_filter, limit, window)

    async def _native(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        window: int,
    ) -> list[BackendHit] | None:
        """Ask the engine's own hybrid query.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            window: How many of each half are fused (and returned at most).

        Returns:
            The hits, best first; ``None`` when the cluster refused the query (then it is not
            asked again).
        """
        words = text_query(manifest_ids, query, tag_filter)
        params: dict[str, str] | None = None
        body: Json
        if self.cluster.flavour == ElasticFlavour.OPENSEARCH:
            knn = self._knn(manifest_ids, vector, tag_filter, window)["query"]
            body = {"size": window, "query": {"hybrid": {"queries": [words, knn]}}}
            params = {"search_pipeline": self.pipeline}
        else:
            knn = self._knn(manifest_ids, vector, tag_filter, window)["knn"]
            body = {
                "size": window,
                "retriever": {
                    "rrf": {
                        "retrievers": [{"standard": {"query": words}}, {"knn": knn}],
                        "rank_window_size": window,
                        "rank_constant": RRF_K,
                    }
                },
            }
        body["_source"] = ["manifest_id", "chunk_id"]
        answer = await self.cluster.send(
            HTTPMethod.POST,
            f"/{self.index(space.id)}/_search",
            body=body,
            params=params,
            allow=(HTTPStatus.BAD_REQUEST, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND),
        )
        if answer.status == HTTPStatus.NOT_FOUND:
            return []
        if answer.status >= HTTPStatus.BAD_REQUEST:
            self._fuse_here(error_reason(answer.status, answer.body))
            return None
        return [
            BackendHit(
                manifest_id=h["_source"]["manifest_id"],
                chunk_id=ChunkId(h["_source"]["chunk_id"]),
                score=float(h["_score"]),
            )
            for h in answer.body.get("hits", {}).get("hits", [])
        ]

    async def _fused(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
        window: int,
    ) -> list[BackendHit]:
        """Ask the BM25 and kNN halves apart and fuse them with reciprocal rank fusion.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.
            window: How many of each half are fused.

        Returns:
            The fused hits, best first.
        """
        body = {"size": window, "query": text_query(manifest_ids, query, tag_filter)}
        words = await self.cluster.ranked(self.index(space.id), body)
        near = await self.nearest(space, manifest_ids, vector, tag_filter, window)
        fused = fuse_across_manifests(
            [(h.manifest_id, h.chunk_id) for h in words],
            [(h.manifest_id, h.chunk_id) for h in near],
        )
        return [
            BackendHit(manifest_id=f.manifest_id, chunk_id=f.chunk_id, score=f.score)
            for f in fused[:limit]
        ]

    def _knn(
        self, manifest_ids: Sequence[str], vector: Sequence[float], tag_filter: TagFilter, k: int
    ) -> Json:
        """Return the engine's filtered kNN search, as the part of a search body it goes in.

        Args:
            manifest_ids: The versions searched (filtered before ranking).
            vector: The query's vector.
            tag_filter: Which chunks may be returned (filtered before ranking).
            k: How many neighbours.

        Returns:
            ``{"knn": ...}`` (Elasticsearch) or ``{"query": {"knn": ...}}`` (OpenSearch).
        """
        wanted = {"bool": {"filter": filters(manifest_ids, tag_filter)}}
        values = [float(v) for v in vector]
        if self.cluster.flavour == ElasticFlavour.OPENSEARCH:
            return {"query": {"knn": {"vector": {"vector": values, "k": k, "filter": wanted}}}}
        candidates = min(max(k, self.cluster.options.num_candidates), ELASTIC_MAX_CANDIDATES)
        return {
            "knn": {
                "field": "vector",
                "query_vector": values,
                "k": k,
                "num_candidates": candidates,
                "filter": wanted,
            }
        }

    def _fuse_here(self, reason: str) -> None:
        """Stop asking the native hybrid query, and say why once.

        Args:
            reason: What the cluster answered.
        """
        if self.native:
            logger.warning(
                "The %s cluster refused its native hybrid query (%s): hybrid searches fuse "
                "BM25 and kNN in ExactDocs instead (reciprocal rank fusion).",
                self.cluster.name,
                reason,
            )
        self.native = False
