"""Embedding models: one ready to call, and the binder that makes it from the factory's handle."""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.retrieval.models import EmbeddedTexts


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


class EmbeddingModels(Protocol):
    """Turns the embedder handle ``ModelFactory.embedder`` built into ``Embeddings``."""

    def bind(
        self, handle: object, *, name: str, dimensions: int | None, batch_size: int
    ) -> Embeddings:
        """Wrap the handle.

        Args:
            handle: What ``ModelFactory.embedder`` returned (a pydantic-ai ``Embedder``).
            name: The role's model, ``<profile>:<model>``, for messages.
            dimensions: The configured dimensions, sent with every call; ``None``: the model's.
            batch_size: The most texts per call.

        Returns:
            The model.
        """
        ...
