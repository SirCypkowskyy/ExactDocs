"""The ``bm25`` pipeline: the full-text index alone."""

from dataclasses import dataclass

from exactdocs.retrieval.models import PipelineAnswer, PipelineRequest, RetrievalMode
from exactdocs.retrieval.ports.driven import SearchIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class Bm25Pipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``bm25``: the full-text index alone."""

    search: SearchIndex
    """The full-text index."""

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Rank the version's chunks with BM25.

        Args:
            request: What to search; reranking happens after it (``RetrievalModes.rerank``).

        Returns:
            The best hits, and whether more matched than the limit allowed.
        """
        # One more than asked for tells whether the answer was cut short.
        found = await self.search.search(
            request.version.manifest_id, request.query, request.tag_filter, request.limit + 1
        )
        return PipelineAnswer(
            mode=RetrievalMode.BM25,
            hits=tuple(found[: request.limit]),
            candidates=len(found),
            reranked=0,
            complete=len(found) <= request.limit,
        )
