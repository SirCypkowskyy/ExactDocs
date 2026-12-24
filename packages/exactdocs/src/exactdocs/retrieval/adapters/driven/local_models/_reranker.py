"""Reranking with a cross-encoder in this process."""

import math
from collections.abc import Sequence
from concurrent.futures import Executor
from dataclasses import dataclass, field
from functools import partial

from exactdocs.retrieval.adapters.driven.local_models._executor import run
from exactdocs.retrieval.adapters.driven.local_models._loaded import CrossEncoderModel
from exactdocs.retrieval.constants._ai import (
    LOCAL_MODEL_ERRORS,
    LOCAL_RERANK_BATCH,
)
from exactdocs.retrieval.errors import (
    RerankerError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalReranker:
    """Implements ``ports.driven.Reranker`` with a cross-encoder in this process."""

    model: CrossEncoderModel = field(repr=False)
    """The loaded cross-encoder, shared by every caller in this process."""
    executor: Executor = field(repr=False)
    """Runs the calls on the query-time pool (never behind an embedding job's batches)."""
    errors: tuple[type[Exception], ...] = LOCAL_MODEL_ERRORS
    """What a failed call raises (ONNX Runtime's errors among them)."""

    async def rerank(self, query: str, documents: Sequence[str]) -> Sequence[float]:
        """Score each document against the query.

        Args:
            query: The query text.
            documents: The candidates' text.

        Returns:
            One score per document, in their order, from 0 to 1: the sigmoid of the model's
            logit, as TEI and sentence-transformers give it (#747).

        Raises:
            RerankerError: The model failed or answered with the wrong number of scores.
        """
        if not documents:
            return []
        try:
            scores = await run(self.executor, partial(self._scores, query, list(documents)))
        except self.errors as error:
            message = f"the local model failed ({type(error).__name__})"
            raise RerankerError(message) from None
        if len(scores) != len(documents):
            message = f"the local model gave {len(scores)} scores for {len(documents)} texts"
            raise RerankerError(message)
        return scores

    def _scores(self, query: str, documents: list[str]) -> list[float]:
        """Score (in the executor).

        Args:
            query: The query text.
            documents: The documents.

        Returns:
            The sigmoid of each logit fastembed gives.
        """
        return [
            _sigmoid(float(s))
            for s in self.model.rerank(query, documents, batch_size=LOCAL_RERANK_BATCH)
        ]


def _sigmoid(logit: float) -> float:
    """Map a logit to 0..1 without overflowing; a non-finite one stays as it is (refused later).

    Args:
        logit: The logit.

    Returns:
        Its sigmoid.
    """
    if not math.isfinite(logit):
        return logit
    if logit >= 0:
        return 1 / (1 + math.exp(-logit))
    return math.exp(logit) / (1 + math.exp(logit))
