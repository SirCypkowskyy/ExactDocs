"""The ``hybrid_hyde`` pipeline: hybrid search by a hypothetical answer (HyDE)."""

import asyncio
import logging
from collections.abc import Awaitable
from contextlib import suppress
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._cache import HYDE_ANSWER_CACHE
from exactdocs.retrieval.constants._modes import HYDE_TIMEOUT
from exactdocs.retrieval.errors import (
    HypothesisCacheError,
    LlmBudgetReachedError,
    LlmFailedError,
    ProviderUnsupportedError,
)
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    AiCaller,
    FallbackReason,
    HydeKey,
    LlmStep,
    ModelRef,
    PipelineAnswer,
    PipelineRequest,
    ProviderProfile,
    RetrievalMode,
    SearchableVersion,
    ThinkingLevel,
)
from exactdocs.retrieval.ports.driven import (
    HypotheticalAnswerCache,
    HypotheticalAnswers,
    SearchTracer,
)
from exactdocs.retrieval.use_cases._pipelines._hybrid import HybridPipeline
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs.retrieval.use_cases._tracing import UntracedSearches

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class HydePipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``hybrid_hyde`` (RET-03).

    The ``llm`` role writes a short hypothetical answer to the query (HyDE, Gao et al. 2022); its
    embedding, closer to the docs' wording than the question's, searches the vector half, while
    BM25 keeps the query itself (``HybridPipeline.fuse``). The answer is cached per normalized
    query (an HMAC under ``cache_key``), manifest and model, so a repeated query of the same
    version calls no LLM; a cache hit is no LLM call, so ``ModeBudgets.within_budget`` lets it
    through even with a budget used up or the rate limit reached, and does not count it. A cache
    that cannot be read is a miss, one that cannot be written costs a call next time only.

    A call runs within the budgets of #95: ``within_budget`` checked them and the rate limit
    before, and the harness ``SpendLimits`` checks them at the request itself. Whatever stops the
    step never fails the search: a budget answers hybrid with ``llm_budget_reached``, an LLM
    error, an unusable answer or no answer within ``timeout`` with ``llm_unavailable``. When the
    hybrid answer itself falls back too (its query embedding failed), the reason given is
    hybrid's, as it names the mode that really answered (BM25). A timeout that strikes after the
    provider answered may cancel ``SpendLimits`` while it records the spend, which is then lost:
    as rare as the in-flight overshoot the decision record already accepts. Cache hits are not
    counted in ``exactdocs.ai.cache_hits`` (cache ``hyde_answer``).
    Nothing of a library with AI off is sent. Spans and logs never hold the query or the answer.
    """

    hybrid: HybridPipeline
    """Fuses BM25 on the query with the vectors nearest to the hypothetical answer."""
    providers: AiProviders
    """Resolves and builds the library's ``llm`` role, from the profile as it is now."""
    writer: HypotheticalAnswers
    """Writes the hypothetical answer (pydantic-ai)."""
    cache: HypotheticalAnswerCache
    """Hypothetical answers already written."""
    cache_key: bytes
    """The instance's key for the HMAC of the queries in ``cache`` (from its secret key)."""
    spend: AiSpend
    """The budgets, the prices and the clock of the step."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the step (``<search>.hyde``), without the query text."""
    timeout: float = HYDE_TIMEOUT
    """Seconds to wait for the hypothetical answer before answering with hybrid alone."""

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Search by the query's hypothetical answer, or by the query when there is none.

        Args:
            request: What to search; ``space`` is the space to search.

        Returns:
            The ``hybrid_hyde`` answer; or hybrid's (BM25's when the vectors cannot be used),
            with the reason the hypothetical answer was not used (hybrid's own when it has one).
        """
        hypothesis = request.hypothesis or await self._hypothesis(request)
        if request.hypothesis is not None:
            self.tracer.cache_hit(cache=HYDE_ANSWER_CACHE, mode=RetrievalMode.HYBRID_HYDE.value)
        if isinstance(hypothesis, FallbackReason):
            answer = await self.hybrid.run(request)
            return answer if answer.fallback_reason else replace(answer, fallback_reason=hypothesis)
        return await self.hybrid.fuse(request, embed=hypothesis, mode=RetrievalMode.HYBRID_HYDE)

    async def cached_answer(self, version: SearchableVersion, query: str) -> str | None:
        """Read the query's cached hypothetical answer for the version (no LLM call).

        Args:
            version: The version searched.
            query: The query text.

        Returns:
            The answer, or ``None`` when there is none (or AI is off for the library).
        """
        ai = await self.providers.library_modes.ai_of(version.library)
        if not ai.enabled:
            return None
        found = await self.providers.profile_for(ModelRole.LLM, version.library, ai)
        if found is None:
            return None
        return await self._cached(
            HydeKey.of(version.manifest_id, found[0], query, key=self.cache_key)
        )

    async def _cached(self, key: HydeKey) -> str | None:
        """Read a cached answer; a cache that cannot be read is a miss.

        Args:
            key: The answer's key.

        Returns:
            The answer, or ``None``.
        """
        try:
            return await self._cache_call(self.cache.get(key))
        except HypothesisCacheError:  # never a failed search: the LLM is asked instead
            return None

    async def _cache_call[T](self, call: Awaitable[T]) -> T:
        """Await a call to the cache, turning any failure into ``HypothesisCacheError``.

        Args:
            call: The call.

        Returns:
            Its result.

        Raises:
            HypothesisCacheError: The call failed; only the error's class is logged, never its
                message, which may hold the stored answer.
        """
        try:
            return await call
        except Exception as error:
            logger.warning("the HyDE cache failed: %s", type(error).__name__)
            raise HypothesisCacheError(type(error).__name__) from error

    async def _hypothesis(self, request: PipelineRequest) -> str | FallbackReason:
        """Read the cached hypothetical answer, or have the ``llm`` role write it.

        Args:
            request: The search.

        Returns:
            The answer, or why there is none.
        """
        library = request.version.library
        ai = await self.providers.library_modes.ai_of(library)
        if not ai.enabled:
            return FallbackReason.MODE_UNAVAILABLE  # AI off: the query is never sent
        found = await self.providers.profile_for(ModelRole.LLM, library, ai)
        if found is None:  # the role went away since the mode was chosen
            return FallbackReason.MODE_UNAVAILABLE
        ref, profile = found
        key = HydeKey.of(request.version.manifest_id, ref, request.query, key=self.cache_key)
        if (cached := await self._cached(key)) is not None:
            self.tracer.cache_hit(cache=HYDE_ANSWER_CACHE, mode=RetrievalMode.HYBRID_HYDE.value)
            return cached
        step = LlmStep(
            caller=AiCaller(library=library.casefold(), user=request.caller),
            budgets=self.spend.budgets_for(ai),
            price=self.spend.prices.price(ref, profile.kind.value),
            clock=self.spend.clock.now,
        )
        try:
            thinking = await self.providers.thinking_of(ModelRole.LLM, ai)
            with self.tracer.span(f"{request.search}.hyde", mode=RetrievalMode.HYBRID_HYDE.value):
                async with asyncio.timeout(self.timeout):
                    text = await self._written(request.query, ref, profile, step, thinking)
        except LlmBudgetReachedError:
            return FallbackReason.LLM_BUDGET_REACHED
        except LlmFailedError, ProviderUnsupportedError, TimeoutError:
            return FallbackReason.LLM_UNAVAILABLE
        # A cache that cannot be written costs a call next time only.
        with suppress(HypothesisCacheError):
            await self._cache_call(self.cache.put(key, text, self.spend.clock.now()))
        return text

    async def _written(
        self,
        query: str,
        ref: ModelRef,
        profile: ProviderProfile,
        step: LlmStep,
        thinking: ThinkingLevel | None,
    ) -> str:
        """Build the ``llm`` role's model and have it write the hypothetical answer.

        Args:
            query: The query text.
            ref: The role's model.
            profile: Its profile, as it is now.
            step: Who it counts to and the budgets it runs within.
            thinking: The role's thinking level for the library.

        Returns:
            The answer, stripped.

        Raises:
            LlmBudgetReachedError: A budget refused the request.
            LlmFailedError: The model failed, answered nothing, or anything else went wrong
                building or calling it; only the error's type is kept, never its message,
                which may echo a request, a key or the query. ``CancelledError`` is no
                ``Exception``, so cancelling a search still propagates.
            ProviderUnsupportedError: This process cannot call the model.
        """
        try:
            model = await self.providers.factory.chat_model(profile, ref.model, thinking=thinking)
            written = await self.writer.write(model, query, step=step)
        except LlmBudgetReachedError, LlmFailedError, ProviderUnsupportedError:
            raise
        except Exception as error:  # never a failed search (RET-03)
            logger.warning(
                "hybrid_hyde search answers hybrid: the hypothetical answer raised %s",
                type(error).__name__,
            )
            raise LlmFailedError(str(ref), type(error).__name__) from error
        text = written.text.strip()
        if not text:
            raise LlmFailedError(str(ref), "an empty answer")
        return text
