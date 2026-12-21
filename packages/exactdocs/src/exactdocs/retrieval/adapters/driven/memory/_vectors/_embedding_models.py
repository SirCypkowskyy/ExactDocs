"""Embedding models that are all ``HashEmbeddings`` (tests, no provider)."""

from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.memory._vectors._embeddings import HashEmbeddings


@dataclass(frozen=True, slots=True, kw_only=True)
class HashEmbeddingModels:
    """Implements ``ports.driven.EmbeddingModels`` with ``HashEmbeddings`` (tests, no provider).

    The handle the factory built is ignored; what is sent and which model is called is kept.
    """

    size: int = 8
    """The dimensions a model answers when none are configured."""
    sent: list[str] = field(default_factory=list)
    """Every text embedded as a document, in order."""
    calls: list[str] = field(default_factory=list)
    """The model of every call, in order."""
    by_terms: bool = False
    """Hash terms rather than whole texts (see ``HashEmbeddings``)."""

    def bind(
        self, handle: object, *, name: str, dimensions: int | None, batch_size: int
    ) -> HashEmbeddings:
        """Make a hash model.

        Args:
            handle: Ignored.
            name: ``<profile>:<model>``.
            dimensions: The configured dimensions, else ``size``.
            batch_size: Texts per call.

        Returns:
            The model.
        """
        del handle
        return HashEmbeddings(
            name=name,
            size=dimensions or self.size,
            batch_size=batch_size,
            sent=self.sent,
            calls=self.calls,
            by_terms=self.by_terms,
        )
