"""Reranking by the LLM judge: one call rates every candidate that fits."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.errors import (
    InvalidJudgmentError,
    LlmBudgetReachedError,
    LlmFailedError,
    RerankerError,
)
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    AiCaller,
    Budgets,
    FallbackReason,
    JudgedCandidate,
    LlmStep,
    ModeChoice,
    PipelineAnswer,
    RerankLimits,
    SearchableVersion,
    SearchHit,
    judge_window,
    judged_scores,
)
from exactdocs.retrieval.ports.driven import CandidateJudge
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._reranking._failures import error_kind, fallen_back
from exactdocs.retrieval.use_cases._results import reorder, weak_match
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs_kernel import SystemClock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class JudgeReranking:
    """Reorders a search's best candidates by the LLM judge's ratings (#96), for ``Reranking``.

    The judge is the library's ``judge`` role (its override, else the instance's, else the ``llm``
    role), called once for the candidates that fit one bounded call, within
    ``limits.judge_timeout`` and the budgets of every LLM step. Its ratings are checked again
    (``judged_scores``): it can only reorder the candidates it was given, never add, drop or
    rewrite one. Whatever stops it never fails the search: the candidates keep the mode's order,
    with the reason.
    """

    providers: AiProviders
    """Resolves and builds the library's judge."""
    limits: RerankLimits = field(default_factory=RerankLimits)
    """The instance's top N and timeouts."""
    judge: CandidateJudge | None = None
    """Rates the candidates with the ``judge`` role (pydantic-ai); none: the judge never
    reranks (``reranker_failed``)."""
    spend: AiSpend | None = None
    """The budgets, the prices and the clock of the judge's step; none: no budget applies."""

    async def judged(
        self,
        version: SearchableVersion,
        query: str,
        answer: PipelineAnswer,
        choice: ModeChoice,
        kept: Sequence[SearchHit],
        texts: Sequence[str],
    ) -> PipelineAnswer:
        """Have the judge rate the candidates in one call, and reorder them by its ratings.

        Args:
            version: The version searched.
            query: The query text.
            answer: The pipeline's answer, its first hits the candidates.
            choice: The search's choice: its caller and the library's overrides.
            kept: The candidates whose chunk exists, best first.
            texts: Their text, in the same order.

        Returns:
            The answer reordered, or in its own order with a fallback reason.
        """
        offered = [
            JudgedCandidate(chunk_id=h.chunk_id, text=text)
            for h, text in zip(kept, texts, strict=True)
        ]
        # Only the best candidates that fit one bounded call are judged; the rest keep their
        # order after them (never a call the token limit would stop once it was paid for).
        window = judge_window(query, offered)
        if window == 0:
            logger.warning(
                "the judge of %s was not called: not one candidate fits a call; the search "
                "keeps its order",
                version.library,
            )
            return fallen_back(answer, FallbackReason.RERANKER_FAILED)
        candidates = offered[:window]
        judged = kept[:window]
        try:
            async with asyncio.timeout(self.limits.judge_timeout):
                scores = await self._judge_scores(version.library, query, candidates, choice)
        except TimeoutError:
            logger.warning(
                "the judge of %s did not answer within %ss: the search keeps its order",
                version.library,
                self.limits.judge_timeout,
            )
            return fallen_back(answer, FallbackReason.RERANKER_TIMEOUT)
        except LlmBudgetReachedError:
            logger.info(
                "a budget stopped the judge of %s: the search keeps its order", version.library
            )
            return fallen_back(answer, FallbackReason.LLM_BUDGET_REACHED)
        except RerankerError as error:
            logger.warning(
                "the judge of %s failed: %s; the search keeps its order", version.library, error
            )
            return fallen_back(answer, FallbackReason.RERANKER_FAILED)
        return replace(
            answer,
            hits=(*reorder(judged, scores), *kept[window:], *answer.hits[len(kept) :]),
            reranked=window,
            weak_match=weak_match(choice.models.get(ModelRole.JUDGE), max(scores)),
        )

    async def _judge_scores(
        self,
        library: str,
        query: str,
        candidates: Sequence[JudgedCandidate],
        choice: ModeChoice,
    ) -> tuple[float, ...]:
        """Build the library's judge from the profile as it is now and have it rate.

        Args:
            library: The library searched.
            query: The query text.
            candidates: The candidates.
            choice: The search's choice: its caller and the library's overrides.

        Returns:
            One score per candidate, in their order.

        Raises:
            LlmBudgetReachedError: A budget refused the request.
            RerankerError: No judge resolves, it cannot be built or called, it failed, or its
                ratings are not exactly one bounded score per candidate; only the kind of
                failure is kept, never a message that may echo the prompt.
        """
        if self.judge is None:
            reason = "no judge can run here"
            raise RerankerError(reason)
        ai = choice.library_ai or await self.providers.library_modes.ai_of(library)
        found = await self.providers.profile_for(ModelRole.JUDGE, library, ai)
        if found is None:  # AI off, no role, or a profile that no longer exists
            reason = "no judge resolves for the library"
            raise RerankerError(reason)
        ref, profile = found
        spend = self.spend
        step = LlmStep(
            caller=AiCaller(library=library.casefold(), user=choice.caller),
            budgets=spend.budgets_for(ai) if spend is not None else Budgets(),
            price=spend.prices.price(ref, profile.kind.value) if spend is not None else None,
            clock=spend.clock.now if spend is not None else SystemClock().now,
        )
        try:
            thinking = await self.providers.thinking_of(ModelRole.JUDGE, ai)
            model = await self.providers.factory.chat_model(profile, ref.model, thinking=thinking)
            verdict = await self.judge.judge(model, query, candidates, step=step)
            return judged_scores(candidates, verdict.ratings)
        except LlmBudgetReachedError:
            raise
        except LlmFailedError as error:
            reason = f"it failed ({error.reason})"
            raise RerankerError(reason) from error
        except InvalidJudgmentError as error:
            reason = f"its ratings were refused ({error.fault})"
            raise RerankerError(reason) from error
        except Exception as error:  # a judge problem never fails a search; re-raised as ours
            reason = f"it failed ({error_kind(error)})"
            raise RerankerError(reason) from error
