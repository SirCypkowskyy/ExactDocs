"""Rerankers: a model that scores candidates against a query."""

from collections.abc import Sequence
from typing import Protocol


class Reranker(Protocol):
    """Scores candidates against a query: a cross-encoder behind an endpoint, or in process.

    ``ModelFactory.reranker`` builds one for a profile and a model: the HTTP adapter in the
    Cohere-compatible or the TEI dialect (#93), fastembed's cross-encoder (#245). It receives the
    query text and the candidates' chunk text only, never a library name, a version or a user.
    The caller bounds every call with a timeout and keeps its own order when the call fails.
    """

    async def rerank(self, query: str, documents: Sequence[str]) -> Sequence[float]:
        """Score each document's relevance to the query.

        Args:
            query: The query text.
            documents: The candidates' text, best first as the search found them.

        Returns:
            One score per document, in their order; higher is more relevant. A cross-encoder's
            is from 0 to 1, its sigmoid, as TEI and sentence-transformers give it: the
            thresholds of ``WEAK_MATCH_BELOW`` are in that scale.

        Raises:
            RerankerError: The call failed, or its answer cannot be used.
        """
        ...
