"""What a search's LLM step and paid rerank may spend before they run."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.models import (
    AgentCacheLookup,
    AiCaller,
    BudgetLimit,
    FallbackReason,
    ModeChoice,
    RerankWith,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import RetrievalPipeline
from exactdocs.retrieval.use_cases._pipelines import AgenticPipeline, HydePipeline
from exactdocs.retrieval.use_cases._reranking import Reranking
from exactdocs.retrieval.use_cases._spending import AiSpend


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeBudgets:
    """Skips the LLM step or the paid rerank a budget or the rate limit refuses (#95).

    ``RetrievalModes.budgets`` builds it from its own fields. A cached hypothetical or agentic
    answer makes no LLM call, so no limit applies to it. Without ``spend`` nothing is skipped.
    """

    pipelines: Mapping[RetrievalMode, RetrievalPipeline]
    """The pipeline of each mode this build can run; BM25 always."""
    spend: AiSpend | None = None
    """The budgets and the LLM search rate limit; without it no step is ever skipped for them."""
    reranking: Reranking | None = None
    """Reorders the best candidates when a reranker is configured; none: nothing is reranked."""

    async def within_budget(
        self,
        choice: ModeChoice,
        *,
        library: str,
        caller: str | None,
        version: SearchableVersion | None = None,
        query: str | None = None,
        tag_filter: TagFilter | None = None,
        limit: int | None = None,
    ) -> ModeChoice:
        """Skip the LLM step or the paid rerank a budget or the rate limit does not allow now.

        Called by the search use cases once the version resolved (a search of an unknown
        library or ref uses up nothing), before every later stage (the pipeline, a rerank),
        which all see the same choice. A HyDE search whose hypothetical answer is cached makes no
        LLM call: it is neither refused by a budget nor counted against the rate limit. Nor is
        an agentic search the agentic answer cache answers: it is looked up first, once.

        Args:
            choice: The mode picked by ``choose``.
            library: The library searched, any letter case.
            caller: The account searching; ``None`` for a stdio MCP process.
            version: The version searched, to look for a cached hypothetical or agentic answer.
            query: The query text, likewise.
            tag_filter: The search's tag filter, part of a cached agentic answer's scope.
            limit: How many hits the caller shows at most (a cached agentic answer must hold
                as many).

        Returns:
            The choice, or the cheaper one without the LLM step, or the same without reranking,
            with the reason.
        """
        choice = replace(choice, caller=caller)
        lookup = await self._cached_agentic(choice, version, query, tag_filter, limit)
        if lookup is not None:
            choice = replace(choice, agent_cache=lookup)
        if self.spend is None:
            return choice
        who = AiCaller(library=library.casefold(), user=caller)
        own = None if choice.library_ai is None else choice.library_ai.budgets
        counted: FallbackReason | bool = False  # the LLM step's check: refused, passed, none
        if (hypothesis := await self._cached_hypothesis(choice, version, query)) is not None:
            choice = replace(choice, hypothesis=hypothesis)  # no LLM call: no limit applies
        elif lookup is not None and lookup.hit is not None:
            pass  # answered from the agentic answer cache: no LLM call, no limit applies
        elif choice.mode.needs_llm:
            if (reason := await self.spend.llm_step(who, own)) is not None:
                choice = choice.without_llm(reason)
                counted = reason
            else:
                counted = True
        if choice.rerank and choice.reranker is RerankWith.JUDGE:
            return await self._judge_within_budget(self.spend, choice, who, own, counted=counted)
        if choice.rerank and (self.spend.budgets.limits or own):  # no limit: no need for its kind
            choice = await self._with_reranker_profile(choice, who.library)
            if (
                choice.rerank
                and self._paid_rerank(choice)
                and (reason := await self.spend.paid_call(who, own)) is not None
            ):
                choice = replace(
                    choice, rerank=False, fallback_reason=choice.fallback_reason or reason
                )
        return choice

    async def _cached_agentic(
        self,
        choice: ModeChoice,
        version: SearchableVersion | None,
        query: str | None,
        tag_filter: TagFilter | None,
        limit: int | None,
    ) -> AgentCacheLookup | None:
        """Look an agentic search up in the agentic answer cache (no LLM call).

        Args:
            choice: The mode picked.
            version: The version searched, if known.
            query: The query text, if known.
            tag_filter: The search's tag filter, if known.
            limit: How many hits the caller shows, if known.

        Returns:
            The lookup of an ``agentic`` search with a cache (a hit or a miss to store), else
            ``None``.
        """
        if (
            choice.mode is not RetrievalMode.AGENTIC
            or version is None
            or query is None
            or tag_filter is None
            or limit is None
        ):
            return None
        agentic = self.pipelines.get(RetrievalMode.AGENTIC)
        if not isinstance(agentic, AgenticPipeline):
            return None
        return await agentic.cached_answer(
            version,
            query,
            tag_filter,
            choice.depth(limit),
            caller=choice.caller,
            ai=choice.library_ai,
        )

    async def _cached_hypothesis(
        self, choice: ModeChoice, version: SearchableVersion | None, query: str | None
    ) -> str | None:
        """Read a HyDE search's cached hypothetical answer, if it has one (no LLM call then).

        Args:
            choice: The mode picked.
            version: The version searched, if known.
            query: The query text, if known.

        Returns:
            The answer of a ``hybrid_hyde`` search whose answer is cached, else ``None``.
        """
        if choice.mode is not RetrievalMode.HYBRID_HYDE or version is None or query is None:
            return None
        hyde = self.pipelines.get(RetrievalMode.HYBRID_HYDE)
        return await hyde.cached_answer(version, query) if isinstance(hyde, HydePipeline) else None

    async def _with_reranker_profile(self, choice: ModeChoice, library: str) -> ModeChoice:
        """Read the cross-encoder's profile once for this search, unless it was read already.

        Args:
            choice: The choice; the judge has no cross-encoder profile to read.
            library: The library searched.

        Returns:
            The choice carrying the profile read, or the same without reranking and the reason
            when it cannot be read (``Reranking.profile``): a reranker problem never fails a
            search.
        """
        if (
            self.reranking is None
            or choice.reranker is RerankWith.JUDGE
            or choice.reranker_profile is not None
        ):
            return choice
        found = await self.reranking.profile(library, choice.library_ai)
        if isinstance(found, FallbackReason):
            return replace(choice, rerank=False, fallback_reason=choice.fallback_reason or found)
        return replace(choice, reranker_profile=found)

    @staticmethod
    def _paid_rerank(choice: ModeChoice) -> bool:
        """Say whether the search's cross-encoder costs money (any but an in-process one).

        Args:
            choice: The choice, carrying the reranker's profile when it was read.

        Returns:
            False only for a reranker whose profile is ``local``; True when it was not read (there
            is no ``Reranking`` to read it).
        """
        found = choice.reranker_profile
        return found is None or found[1].kind.value not in FREE_PROFILE_KINDS

    @staticmethod
    async def _judge_within_budget(
        spend: AiSpend,
        choice: ModeChoice,
        who: AiCaller,
        own: Sequence[BudgetLimit] | None,
        *,
        counted: FallbackReason | bool,
    ) -> ModeChoice:
        """Skip the judge a budget or the LLM search rate limit does not allow now.

        The judge is an LLM step: a search whose own LLM step was refused skips it for the same
        reason, without asking again; one whose LLM step was allowed (and so counted against the
        rate limit) checks only the budgets; any other is checked and counted as an LLM search.

        Args:
            spend: The budgets and the LLM search rate limit.
            choice: The choice, after its own LLM step was checked.
            who: The library and the account searching.
            own: The library's own budgets as already read.
            counted: The reason the search's LLM step was refused, True when it was allowed,
                False when it has none (or answered from the cache).

        Returns:
            The choice, or the same without reranking, with the reason.
        """
        if isinstance(counted, FallbackReason):
            reason: FallbackReason | None = counted
        elif counted:
            reason = await spend.paid_call(who, own)
        else:
            reason = await spend.llm_step(who, own)
        if reason is None:
            return choice
        return replace(
            choice, rerank=False, reranker=None, fallback_reason=choice.fallback_reason or reason
        )
