"""Reranking a search's answer, and recording what a cross-encoder spent."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace

from exactdocs.retrieval.constants._queries import CHARS_PER_TOKEN
from exactdocs.retrieval.models import (
    AiCaller,
    ChunkId,
    FallbackReason,
    ModeChoice,
    PipelineAnswer,
    RerankWith,
    SearchableVersion,
    StoredChunk,
)
from exactdocs.retrieval.use_cases._reranking import Reranking, fallen_back
from exactdocs.retrieval.use_cases._spending import AiSpend

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeReranking:
    """Reranks a search's answer as its choice says, and records a cross-encoder's spend.

    ``RetrievalModes.reranks`` builds it from its own fields. Neither a reranker that fails
    (``Reranking``) nor a spend that cannot be recorded ever fails the search.
    """

    reranking: Reranking | None = None
    """Reorders the best candidates when a reranker is configured; none: nothing is reranked."""
    spend: AiSpend | None = None
    """The budgets, the prices and the ledger a cross-encoder's spend is recorded in."""

    async def rerank(
        self, choice: ModeChoice, version: SearchableVersion, query: str, answer: PipelineAnswer
    ) -> tuple[PipelineAnswer, Mapping[ChunkId, StoredChunk]]:
        """Reorder the best candidates of ``answer`` with the library's reranker, if it reranks.

        Args:
            choice: The mode picked by ``choose``: whether to rerank, and how many.
            version: The version searched (its library resolves the reranker).
            query: The query text.
            answer: What ``run`` found.

        Returns:
            The reranked answer; on a timeout or a failure, the answer in its own order with a
            fallback reason. Never raises for the reranker. Also the chunks it read, by ID.
        """
        if not choice.rerank or self.reranking is None or answer.reranked:
            return answer, {}  # nothing reranks, or the vector backend's own ranker did (#473)
        if choice.reranker is not RerankWith.JUDGE and choice.reranker_profile is None:
            found = await self.reranking.profile(version.library, choice.library_ai)
            if isinstance(found, FallbackReason):
                return fallen_back(answer, found), {}
            choice = replace(choice, reranker_profile=found)  # its spend is recorded from it too
        reranked, read = await self.reranking.apply(version, query, answer, choice)
        # The judge's spend is recorded by the harness inside its agent; a cross-encoder's here.
        if reranked.reranked and choice.reranker is not RerankWith.JUDGE:
            await self._record_rerank(choice, version, query, reranked, read)
        return reranked, read

    async def _record_rerank(
        self,
        choice: ModeChoice,
        version: SearchableVersion,
        query: str,
        reranked: PipelineAnswer,
        read: Mapping[ChunkId, StoredChunk],
    ) -> None:
        """Record one rerank call in the spend ledger, for the caller's scopes.

        The rerank dialects report no token usage, so its tokens are estimated from what was
        sent (the query and each candidate's text) at ``CHARS_PER_TOKEN``, and priced with the
        price book (the operator's ``[ai.prices]``, zero for ``local``; unpriced otherwise). A
        failure to record is logged and never fails the search.

        Args:
            choice: The search's choice: its caller and the library's overrides.
            version: The version searched.
            query: The query text.
            reranked: The reranked answer; its first ``reranked`` hits were sent.
            read: The candidates' chunks, by ID.
        """
        if self.spend is None or choice.reranker_profile is None:
            return
        try:
            ref, profile = choice.reranker_profile  # as the search read it: no read of its own
            sent = len(query) + sum(
                len(read[h.chunk_id].chunk.content)
                for h in reranked.hits[: reranked.reranked]
                if h.chunk_id in read
            )
            await self.spend.record(
                AiCaller(library=version.library, user=choice.caller).scopes(),
                ref=ref,
                profile_kind=profile.kind.value,
                input_tokens=-(-sent // CHARS_PER_TOKEN),
            )
        except Exception:
            logger.exception("could not record the spend of a rerank of %s", version.library)
