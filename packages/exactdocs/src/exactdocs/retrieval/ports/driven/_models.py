"""Reranking and embedding model interfaces."""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.retrieval.models import (
    EmbeddedTexts,
)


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


class Embeddings(Protocol):
    """One embedding model, ready to call: chunks and queries in, vectors out (RET-01).

    ``EmbeddingModels.bind`` makes one from the handle the ``ModelFactory`` built, so a profile
    edited over the REST API counts at the next batch. The adapter batches the texts itself and
    asks for the configured dimensions when there are some. Tokens come from the ``usage`` the
    provider returns, never from a tokenizer.
    """

    @property
    def name(self) -> str:
        """The model as the role names it, ``<profile>:<model>``."""
        ...

    async def dimensions(self) -> int:
        """Say how many numbers each vector holds.

        Returns:
            The configured dimensions, or what the model answers for a fixed text (one call,
            no library text, made once per bound model).

        Raises:
            EmbeddingFailedError: The model did not answer.
        """
        ...

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddedTexts:
        """Embed chunks, as documents, in calls of at most ``batch_size`` texts.

        Args:
            texts: The texts.

        Returns:
            One vector per text, in order, and the reported usage.

        Raises:
            EmbeddingFailedError: A call failed or answered with the wrong number of vectors.
        """
        ...

    async def embed_query(self, text: str) -> EmbeddedTexts:
        """Embed a search query, as a query where the model tells the two apart.

        Args:
            text: The query.

        Returns:
            Its one vector and the reported usage.

        Raises:
            EmbeddingFailedError: The call failed.
        """
        ...
