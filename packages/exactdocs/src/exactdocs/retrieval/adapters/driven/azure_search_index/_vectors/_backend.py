"""The vector backend: nearest vectors, and Azure's hybrid and reranked queries."""

from collections.abc import Sequence
from dataclasses import dataclass

from azure.core.exceptions import HttpResponseError
from azure.search.documents.models import VectorizedQuery

from exactdocs.retrieval.adapters.driven.azure_search_index._errors import (
    server_message,
    short_message,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._filters import version_filter
from exactdocs.retrieval.adapters.driven.azure_search_index._hits import ranked_hits, reranked_hits
from exactdocs.retrieval.adapters.driven.azure_search_index._log import logger
from exactdocs.retrieval.adapters.driven.azure_search_index._service import Query
from exactdocs.retrieval.adapters.driven.azure_search_index._vectors._spaces import (
    AzureVectorSpaces,
)
from exactdocs.retrieval.constants._modes import RRF_DEPTH
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_SEMANTIC_DEPTH,
    AZURE_SEARCH_TIE_MARGIN,
    AZURE_SEARCH_VECTOR_FIELD,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendHit,
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    NativeRanking,
    TagFilter,
    TextQuery,
    as_float32,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AzureVectorBackend(AzureVectorSpaces):
    """Implements ``ports.driven.VectorBackend`` on Azure AI Search: an index per space."""

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Find the versions' nearest vectors, pre-filtered to them and the tags.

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
        wanted = limit + AZURE_SEARCH_TIE_MARGIN
        answer = await self.service.search(
            self.space_index(space.id),
            Query(
                where=version_filter(manifest_ids, tag_filter),
                vectors=(self._vector_query(query, wanted),),
                top=wanted,
            ),
        )
        rows = answer.rows
        # Azure scores cosine as 1 / (1 + distance).
        hits = [
            BackendNeighbour(
                manifest_id=str(row["manifest_id"]),
                chunk_id=ChunkId(str(row["chunk_id"])),
                distance=max(0.0, 1.0 / float(row["@search.score"]) - 1.0),
            )
            for row in rows
            if float(row["@search.score"]) > 0
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    async def hybrid_search(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' documents with one Azure hybrid query (RRF of BM25 and vectors).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms (none: the vector query alone).
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The hits, best first (Azure's fused score).
        """
        if not manifest_ids or limit < 1:
            return []
        wanted = limit + AZURE_SEARCH_TIE_MARGIN
        answer = await self.service.search(
            self.space_index(space.id),
            Query(
                where=version_filter(manifest_ids, tag_filter),
                terms=query.terms,
                vectors=(self._vector_query(vector, max(wanted, RRF_DEPTH)),),
                top=wanted,
            ),
        )
        return ranked_hits(answer.rows, limit)

    async def semantic_search(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> NativeRanking:
        """Rank with one Azure hybrid query reranked by the semantic ranker (``semantic``).

        The words and the vector are asked as ``hybrid_search`` asks them (the same filter,
        before ranking), with ``semanticConfiguration`` and the query's text as
        ``semanticQuery``; at least ``AZURE_SEARCH_SEMANTIC_DEPTH`` results are asked, so the
        cut at ``limit`` comes after the reranking. A request the service refuses (the Free
        plan's monthly semantic requests used up) is asked again without the ranker, with a
        warning.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms; the ranker reads its text.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The hits, the reranked ones first; without a semantic configuration or a query
            text, or when the ranker was refused, the hybrid query's, none reranked.

        Raises:
            IndexBackendUnavailableError: The service did not answer.
        """
        text = " ".join(query.text.split())
        if self.semantic is None or not text:
            hits = await self.hybrid_search(space, manifest_ids, query, vector, tag_filter, limit)
            return NativeRanking(hits=tuple(hits), reranked=0)
        if not manifest_ids or limit < 1:
            return NativeRanking(hits=(), reranked=0)
        wanted = max(limit + AZURE_SEARCH_TIE_MARGIN, AZURE_SEARCH_SEMANTIC_DEPTH)
        try:
            answer = await self.service.search(
                self.space_index(space.id),
                Query(
                    where=version_filter(manifest_ids, tag_filter),
                    terms=query.terms,
                    vectors=(self._vector_query(vector, max(wanted, RRF_DEPTH)),),
                    top=wanted,
                    semantic=self.semantic,
                    semantic_query=text,
                ),
            )
        except IndexBackendUnavailableError as error:
            refused = error.__cause__
            if not isinstance(refused, HttpResponseError):
                raise  # the service did not answer: the plain query would not either
            # The service refused the ranker (its plan's monthly requests used up, the
            # configuration deleted): the hybrid query alone, so ExactDocs' reranker reranks.
            logger.warning(
                "%s: the semantic ranker refused the search (HTTP %s: %s); answering without it",
                self.name,
                refused.status_code,
                short_message(server_message(refused), self.service.connection.hidden),
            )
            hits = await self.hybrid_search(space, manifest_ids, query, vector, tag_filter, limit)
            return NativeRanking(hits=tuple(hits), reranked=0)
        return reranked_hits(answer.rows, limit)

    def _vector_query(self, vector: Sequence[float], k: int) -> VectorizedQuery:
        """Return the vector query of a search.

        Args:
            vector: The query's vector.
            k: How many neighbours.

        Returns:
            The query: approximate (HNSW) or exhaustive, as ``vector_search`` says.
        """
        return VectorizedQuery(
            vector=list(as_float32(vector)),
            k_nearest_neighbors=k,
            fields=AZURE_SEARCH_VECTOR_FIELD,
            exhaustive=self.exact,
        )
