"""The embedding models of both kinds of embedder."""

from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.ai_embeddings import PydanticAiEmbeddingModels
from exactdocs.retrieval.adapters.driven.local_models import LocalEmbedder, LocalEmbeddingModels
from exactdocs.retrieval.ports.driven import Embeddings


@dataclass(frozen=True, slots=True, kw_only=True)
class AiEmbeddingModels:
    """Implements ``retrieval.ports.driven.EmbeddingModels`` for both kinds of embedder."""

    def bind(
        self, handle: object, *, name: str, dimensions: int | None, batch_size: int
    ) -> Embeddings:
        """Wrap what ``AiModels.embedder`` built.

        Args:
            handle: A ``LocalEmbedder``, or a pydantic-ai ``Embedder``.
            name: ``<profile>:<model>``.
            dimensions: The configured dimensions, if any.
            batch_size: The most texts per call.

        Returns:
            The model.
        """
        models = (
            LocalEmbeddingModels()
            if isinstance(handle, LocalEmbedder)
            else PydanticAiEmbeddingModels()
        )
        return models.bind(handle, name=name, dimensions=dimensions, batch_size=batch_size)
