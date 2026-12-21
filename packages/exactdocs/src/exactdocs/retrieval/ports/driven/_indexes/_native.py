"""What a vector backend may do itself: fuse keyword and vector search, then rerank that."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from exactdocs.retrieval.models import (
    BackendHit,
    EmbeddingSpace,
    NativeRanking,
    TagFilter,
    TextQuery,
)


@runtime_checkable
class NativeHybrid(Protocol):
    """Optional capability of a ``VectorBackend``: it fuses keyword and vector search itself.

    Its entries carry the chunk text (``IndexEntry.content``), so a backend that can rank both
    (Weaviate, Elasticsearch, Azure AI Search...) implements this and ``hybrid`` asks it once
    instead of fusing BM25 and the vectors with ``convex_fusion``. Without it, ExactDocs
    fuses the two halves itself, as with the database.
    """

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank these versions' entries by the query's words and its vector together.

        Args:
            space: The space the vector belongs to.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector, from the space's model.
            tag_filter: Which chunks may be returned; applied before ranking.
            limit: The most hits.

        Returns:
            The hits, best first (higher score is better).

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...


@runtime_checkable
class NativeRerank(Protocol):
    """Optional capability of a ``NativeHybrid`` backend: it reranks its own hybrid answer (#473).

    A backend with a ranker of its own (Azure AI Search's semantic ranker) implements this, and
    ``HybridPipeline`` asks it instead of ``hybrid`` when the search asks for reranking (the
    rerank flag: a reranker is configured for the library). An answer it reranked is not reranked
    again by ExactDocs; one it could not rerank (``reranked`` 0) is, as without this capability.
    Backends without it keep today's behaviour: ExactDocs' own reranker, or none.
    """

    async def hybrid_reranked(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> NativeRanking:
        """Rank these versions' entries as ``hybrid`` does, then rerank the best with its ranker.

        Args:
            space: The space the vector belongs to.
            manifest_ids: The versions searched.
            query: The query and its terms; the ranker reads ``query.text``.
            vector: The query's vector, from the space's model.
            tag_filter: Which chunks may be returned; applied before ranking.
            limit: The most hits.

        Returns:
            The hits, best first, and how many of the first ones the ranker reordered.

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...
