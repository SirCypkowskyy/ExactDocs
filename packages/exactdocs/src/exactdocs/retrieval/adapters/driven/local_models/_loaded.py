"""The parts of the loaded fastembed models that are called here."""

from collections.abc import Iterable
from concurrent.futures import Executor
from dataclasses import dataclass, field
from typing import Protocol

from exactdocs.retrieval.constants._ai import (
    LOCAL_MODEL_ERRORS,
)


class TextEmbeddingModel(Protocol):
    """The part of fastembed's ``TextEmbedding`` that is called here."""

    def passage_embed(self, texts: Iterable[str], **kwargs: object) -> Iterable[Iterable[float]]:
        """Embed texts as documents.

        Args:
            texts: The texts.
            **kwargs: fastembed's options (``batch_size``).

        Returns:
            One vector (a NumPy array) per text.
        """
        ...

    def query_embed(
        self, query: str | Iterable[str], **kwargs: object
    ) -> Iterable[Iterable[float]]:
        """Embed a query (fastembed 0.10.0 adds no prefix for bge or arctic-embed models).

        Args:
            query: The query.
            **kwargs: fastembed's options.

        Returns:
            One vector per query.
        """
        ...

    def token_count(self, texts: str | Iterable[str], **kwargs: object) -> int:
        """Count the tokens of texts, as the model's tokenizer cuts them.

        Args:
            texts: The texts.
            **kwargs: fastembed's options.

        Returns:
            The tokens.
        """
        ...


class CrossEncoderModel(Protocol):
    """The part of fastembed's ``TextCrossEncoder`` that is called here."""

    def rerank(self, query: str, documents: Iterable[str], **kwargs: object) -> Iterable[float]:
        """Score each document against the query.

        Args:
            query: The query.
            documents: The documents.
            **kwargs: fastembed's options (``batch_size``).

        Returns:
            One score per document, in order.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalEmbedder:
    """What ``ModelFactory.embedder`` builds for a ``local`` profile: a loaded model."""

    model: TextEmbeddingModel = field(repr=False)
    """The loaded model, shared by every caller in this process."""
    dimensions: int
    """How many numbers each of its vectors holds (fixed by the model)."""
    executor: Executor = field(repr=False)
    """Runs the document batches of the embedding jobs, one at a time."""
    query_executor: Executor = field(repr=False)
    """Runs query embeddings, apart from the batches, so a search never waits behind them."""
    errors: tuple[type[Exception], ...] = LOCAL_MODEL_ERRORS
    """What a failed call raises (ONNX Runtime's errors among them)."""
