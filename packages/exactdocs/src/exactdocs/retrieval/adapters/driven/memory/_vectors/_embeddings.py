"""Embeddings made in process from each text's hash (tests, no provider)."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import batched

from exactdocs.retrieval.adapters.driven.memory._vectors._hashing import hash_vector, term_vector
from exactdocs.retrieval.constants._queries import CHARS_PER_TOKEN
from exactdocs.retrieval.models import EmbeddedTexts


@dataclass(frozen=True, slots=True, kw_only=True)
class HashEmbeddings:
    """Implements ``ports.driven.Embeddings`` in process: a vector from each text's hash.

    The same text always gets the same vector, and different texts different ones, so tests can
    tell what was embedded without any provider. ``usage`` is one token per 4 characters. With
    ``by_terms`` each term of the text is hashed into one dimension instead (a bag of words), so
    texts sharing terms are near: a model-free stand-in that lets hybrid search be tested and
    evaluated, though it finds no paraphrase a real model would.
    """

    name: str
    """``<profile>:<model>``."""
    size: int
    """The vectors' dimensions."""
    batch_size: int
    """Texts per call."""
    sent: list[str]
    """Every text embedded as a document, in order (shared with ``HashEmbeddingModels``)."""
    calls: list[str]
    """The model of every call, in order (shared with ``HashEmbeddingModels``)."""
    by_terms: bool = False
    """Hash each term into a dimension (texts sharing terms are near) instead of the whole text."""

    async def dimensions(self) -> int:
        """Say the vectors' size.

        Returns:
            ``size``.
        """
        return self.size

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddedTexts:
        """Embed texts as documents, ``batch_size`` per call.

        Args:
            texts: The texts.

        Returns:
            Their vectors.
        """
        self.sent.extend(texts)
        return self._embed(texts)

    async def embed_query(self, text: str) -> EmbeddedTexts:
        """Embed a query.

        Args:
            text: The query.

        Returns:
            Its vector.
        """
        return self._embed([text])

    def _embed(self, texts: Sequence[str]) -> EmbeddedTexts:
        """Hash each text into a vector, one call per batch.

        Args:
            texts: The texts.

        Returns:
            The vectors and the usage.
        """
        calls = list(batched(texts, self.batch_size, strict=False))
        self.calls.extend(self.name for _ in calls)
        return EmbeddedTexts(
            vectors=tuple(
                term_vector(t, self.size) if self.by_terms else hash_vector(t, self.size)
                for t in texts
            ),
            input_tokens=sum(-(-len(t) // CHARS_PER_TOKEN) for t in texts),
            requests=len(calls),
        )
