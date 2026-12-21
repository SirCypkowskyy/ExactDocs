"""The ``vector`` pipeline: the vectors alone."""

from dataclasses import dataclass

from exactdocs.retrieval.models import PipelineAnswer, PipelineRequest
from exactdocs.retrieval.use_cases._pipelines._hybrid import HybridPipeline


@dataclass(frozen=True, slots=True, kw_only=True)
class VectorPipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``vector`` (#428): the vectors alone.

    The version's chunks nearest to the query's embedding, in the space the gate checked covers
    the version, with no BM25 half: a way to see what the embedding model finds on its own. It
    is never a default. When the vectors cannot be used, BM25 answers with the reason, exactly as
    ``hybrid`` does (it shares its query embedding and its fallbacks).
    """

    hybrid: HybridPipeline
    """Embeds the query and searches the vector store."""

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Rank the version's chunks by their vectors.

        Args:
            request: What to search; ``space`` is the space to search.

        Returns:
            The nearest chunks, or BM25's with the reason the vectors were not used.
        """
        return await self.hybrid.nearest_only(request)
