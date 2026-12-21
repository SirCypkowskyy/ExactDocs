"""Reranking: a cross-encoder or the LLM judge reorders a search's best candidates."""

import asyncio
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.errors import RerankerError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    ChunkId,
    FallbackReason,
    LibraryAi,
    ModeChoice,
    ModelRef,
    PipelineAnswer,
    ProviderProfile,
    RerankLimits,
    RerankWith,
    SearchableVersion,
    SearchHit,
    StoredChunk,
)
from exactdocs.retrieval.ports.driven import CandidateJudge, ChunkRepository, Reranker
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._reranking._failures import called, error_kind, fallen_back
from exactdocs.retrieval.use_cases._reranking._judge import JudgeReranking
from exactdocs.retrieval.use_cases._results import reorder, weak_match
from exactdocs.retrieval.use_cases._spending import AiSpend

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Reranking:
    """Reorders a search's best candidates with a cross-encoder or the LLM judge (RET-02).

    The reranker is the one the library resolves to (its override, else the instance's
    ``reranker`` role), built from its profile as read once for the search (``profile``: bounded
    by ``limits.longest`` and never failing the search either). It receives the query text and the
    candidates' chunk text only, read before the clock starts. Building the reranker and its call
    must finish within the timeout of the profile's kind (``limits.timeout_for``). A reranker
    that does not, that fails, answers something unusable or cannot be built (a profile that
    cannot rerank, a key that no longer opens) never fails the search: the candidates keep the
    mode's order, ``reranked`` stays 0, and the fallback reason says why (when no other reason
    was given already). Failures are logged without the query or any text.

    The judge (#96, ``choice.reranker`` is ``judge``) is the library's ``judge`` role (its
    override, else the instance's, else the ``llm`` role), called once for all the candidates
    within ``limits.judge_timeout`` and the budgets of every LLM step. Its ratings are checked
    again here (``judged_scores``): it can only reorder the candidates it was given, never add,
    drop or rewrite one. A budget used up meanwhile answers ``llm_budget_reached``; a timeout,
    an error or refused ratings ``reranker_timeout`` or ``reranker_failed``.
    """

    providers: AiProviders
    """Resolves and builds the library's reranker and judge."""
    chunks: ChunkRepository
    """Reads the candidates' text."""
    limits: RerankLimits = field(default_factory=RerankLimits)
    """The instance's top N and timeouts."""
    judge: CandidateJudge | None = None
    """Rates the candidates with the ``judge`` role (pydantic-ai); none: the judge never
    reranks (``reranker_failed``)."""
    spend: AiSpend | None = None
    """The budgets, the prices and the clock of the judge's step; none: no budget applies."""

    @property
    def _judging(self) -> JudgeReranking:
        """Reranks with the judge, under the same providers, limits and budgets.

        Returns:
            The judge's reranking.
        """
        return JudgeReranking(
            providers=self.providers, limits=self.limits, judge=self.judge, spend=self.spend
        )

    async def apply(
        self, version: SearchableVersion, query: str, answer: PipelineAnswer, choice: ModeChoice
    ) -> tuple[PipelineAnswer, Mapping[ChunkId, StoredChunk]]:
        """Rerank the first ``choice.rerank_top_n`` hits of ``answer``.

        Args:
            version: The version searched.
            query: The query text.
            answer: The pipeline's answer, best first.
            choice: How many hits to rerank, and the library's overrides read for this search.

        Returns:
            The answer with its first hits reordered by the reranker's score (each carrying it),
            the rest after them in the mode's order with the mode's scores; or the answer in its
            own order, with a fallback reason, when reranking failed. Candidates whose chunk is
            gone are dropped (and no longer counted). Also the chunks read, by ID, so the caller
            need not read them again.
        """
        top_n = choice.rerank_top_n
        head = answer.hits[:top_n]
        if not head:
            return answer, {}
        stored = await self.chunks.get_many(version.manifest_id, [h.chunk_id for h in head])
        # A chunk gone since the search (the manifest was collected) is not sent, nor shown, nor
        # counted, so results and coverage stay consistent.
        kept = tuple(h for h in head if h.chunk_id in stored)
        answer = replace(
            answer,
            hits=(*kept, *answer.hits[top_n:]),
            candidates=answer.candidates - (len(head) - len(kept)),
        )
        if not kept:
            return answer, stored
        texts = [stored[h.chunk_id].chunk.content for h in kept]
        if choice.reranker is RerankWith.JUDGE:
            return await self._judging.judged(version, query, answer, choice, kept, texts), stored
        return await self._cross_encoded(version, query, answer, choice, kept, texts), stored

    async def _cross_encoded(
        self,
        version: SearchableVersion,
        query: str,
        answer: PipelineAnswer,
        choice: ModeChoice,
        kept: Sequence[SearchHit],
        texts: Sequence[str],
    ) -> PipelineAnswer:
        """Have the cross-encoder score the candidates, and reorder them by its scores.

        Args:
            version: The version searched.
            query: The query text.
            answer: The pipeline's answer, its first hits the candidates.
            choice: The search's choice: the library's overrides.
            kept: The candidates whose chunk exists, best first.
            texts: Their text, in the same order.

        Returns:
            The answer reordered, or in its own order with a fallback reason.
        """
        found = choice.reranker_profile
        if found is None:  # not read for this search yet (``ModeReranking.rerank`` reads it)
            found = await self.profile(version.library, choice.library_ai)
            if isinstance(found, FallbackReason):
                return fallen_back(answer, found)
        ref, profile = found
        timeout = self.limits.timeout_for(profile.kind.value)
        try:
            async with asyncio.timeout(timeout):
                reranker = await self._reranker(ref, profile)
                scores = await called(reranker, query, texts)
        except TimeoutError:
            logger.warning(
                "the reranker of %s did not answer within %ss: the search keeps its order",
                version.library,
                timeout,
            )
            return fallen_back(answer, FallbackReason.RERANKER_TIMEOUT)
        except RerankerError as error:
            logger.warning(
                "the reranker of %s failed: %s; the search keeps its order", version.library, error
            )
            return fallen_back(answer, FallbackReason.RERANKER_FAILED)
        if len(scores) != len(kept) or not all(math.isfinite(score) for score in scores):
            logger.warning(
                "the reranker of %s did not answer one finite score per candidate; the search "
                "keeps its order",
                version.library,
            )
            return fallen_back(answer, FallbackReason.RERANKER_FAILED)
        return replace(
            answer,
            hits=(*reorder(kept, scores), *answer.hits[len(kept) :]),
            reranked=len(kept),
            weak_match=weak_match(ref.model, max(scores)),
        )

    async def profile(
        self, library: str, ai: LibraryAi | None
    ) -> tuple[ModelRef, ProviderProfile] | FallbackReason:
        """Read the model and the profile the library's cross-encoder resolves to now.

        Read once per search, for its kind (a budget, the timeout), the reranker built and the
        spend recorded. A stored profile is a database read: it must finish within
        ``limits.longest`` (the kind, and so the timeout, is not known before it), and whatever
        it raises never fails the search (#284).

        Args:
            library: The library searched.
            ai: Its overrides, as read for this search.

        Returns:
            The model and the profile; or ``reranker_timeout`` or ``reranker_failed`` when the
            read did not finish in time, failed (logged by its kind only) or nothing resolves.
        """
        bound = self.limits.longest
        try:
            async with asyncio.timeout(bound):
                return await self._read_profile(library, ai)
        except TimeoutError:
            logger.warning(
                "the reranker profile of %s was not read within %ss: the search keeps its order",
                library,
                bound,
            )
            return FallbackReason.RERANKER_TIMEOUT
        except RerankerError as error:
            logger.warning(
                "the reranker of %s failed: %s; the search keeps its order", library, error
            )
            return FallbackReason.RERANKER_FAILED

    async def _read_profile(
        self, library: str, ai: LibraryAi | None
    ) -> tuple[ModelRef, ProviderProfile]:
        """Read the model and the profile the library's cross-encoder resolves to now.

        Args:
            library: The library searched.
            ai: Its overrides, as read for this search.

        Returns:
            The model and the profile.

        Raises:
            RerankerError: The read failed, however (its text names only the kind of failure),
                or no reranker resolves for the library.
        """
        try:
            found = await self.providers.profile_for(ModelRole.RERANKER, library, ai)
        except Exception as error:  # a reranker problem never fails a search; re-raised as ours
            # Never the error's text: only its kind, which holds no URL, key or path.
            reason = f"its profile could not be read ({error_kind(error)})"
            raise RerankerError(reason) from error
        if found is None:
            reason = "no reranker resolves for the library"
            raise RerankerError(reason)
        return found

    async def _reranker(self, ref: ModelRef, profile: ProviderProfile) -> Reranker:
        """Build the reranker from the profile read for this search.

        Args:
            ref: The model.
            profile: Its profile, as read for this search.

        Returns:
            The reranker.

        Raises:
            RerankerError: Building it failed, for whatever reason (the profile cannot rerank
                here, its key does not open, its key file cannot be read, a partly installed SDK).
        """
        try:
            return await self.providers.factory.reranker(profile, ref.model)
        except Exception as error:  # a reranker problem never fails a search; re-raised as ours
            # Never the error's text: only its kind, which holds no key, URL or path.
            reason = f"it could not be built ({error_kind(error)})"
            raise RerankerError(reason) from error
