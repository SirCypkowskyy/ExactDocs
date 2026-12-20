"""Search and the remaining retrieval use cases.

The pipelines, reranking and the modes still live here, with the search across libraries, the
answers and the answer caches that build on them.
"""

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import timedelta

from exactdocs.retrieval.constants import (
    AGENT_STAGE,
    AGENTIC_ANSWER_CACHE,
    ANSWER_STAGE,
    BM25_SIMILARITY,
    CHARS_PER_TOKEN,
    DEFAULT_AGENT_CACHE_THRESHOLD,
    DEFAULT_AGENT_CACHE_TTL_DAYS,
    DEFAULT_BM25_CACHE_THRESHOLD,
    FREE_PROFILE_KINDS,
    HYDE_ANSWER_CACHE,
    HYDE_CACHE_TTL_DAYS,
    HYDE_TIMEOUT,
    MAX_ANSWER_CHARS,
    MAX_ANSWER_LIBRARIES,
    MAX_JUSTIFICATION_CHARS,
    MAX_QUOTE_CHARS,
    MAX_SEARCHED_LIBRARIES,
    PATH_PREFIX_POOL,
    PHRASE_POOL,
    QUERY_EMBEDDING_TIMEOUT,
    READ_BEFORE_STOP,
    RRF_DEPTH,
    SEARCH_ALL,
    SEARCH_DOCS,
    SPEND_INSTANCE_ID,
    SPEND_SCOPE_EMBEDDING,
    SPEND_SCOPE_INSTANCE,
    SPEND_SCOPE_LIBRARY,
    SPEND_SCOPE_USER,
    TOKENS_PER_MILLION,
)
from exactdocs.retrieval.dtos import (
    AnswerAvailabilityOut,
    AnswerLibraryOut,
    AnswerQuery,
    AnswerResult,
    AnswerSourceOut,
    AnswerUsageOut,
    CoverageOut,
    LibraryFacetOut,
    LibrarySearchResultOut,
    PrunedHypothesesOut,
    RetrievalOut,
    SearchAllQuery,
    SearchAllResult,
)
from exactdocs.retrieval.errors import (
    AgentCacheError,
    AgentStoppedError,
    EmbeddingFailedError,
    HypothesisCacheError,
    IndexBackendUnavailableError,
    InvalidJudgmentError,
    InvalidVectorError,
    LlmBudgetReachedError,
    LlmFailedError,
    ModeNotAllowedError,
    ProviderUnsupportedError,
    RerankerError,
    RetiredEmbeddingSpaceError,
    UnavailableModeError,
    UnknownEmbeddingSpaceError,
    VectorDimensionError,
    VectorStoreUnavailableError,
    VersionNotIndexedError,
)
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentCacheAudience,
    AgentCacheLookup,
    AgentCacheScope,
    AgentPick,
    AgentRun,
    AiCaller,
    AnswerCitation,
    AnswerDraft,
    AnswerUsage,
    BudgetLimit,
    Budgets,
    CachedAgentAnswer,
    CachedPick,
    CachedQuestion,
    ChunkId,
    EmbeddedTexts,
    EmbeddingSpace,
    EmbeddingSpaceId,
    FallbackReason,
    GuidanceFiles,
    HydeKey,
    JudgedCandidate,
    LibraryAi,
    LlmStep,
    ManifestHit,
    ModeChoice,
    ModelRef,
    ModelRole,
    ModeRegistry,
    ModeSource,
    NativeRanking,
    PipelineAnswer,
    PipelineRequest,
    ProviderProfile,
    QuotedPhrases,
    RepoGuidance,
    RerankLimits,
    RerankWith,
    ResultGrouping,
    RetrievalMode,
    SearchableVersion,
    SearchHit,
    SpendWindow,
    StoredChunk,
    TagFilter,
    TextQuery,
    ThinkingLevel,
    VectorHit,
    convex_fusion,
    convex_fusion_across_manifests,
    judge_window,
    judged_scores,
    search_terms,
    source_link,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    AgentAnswerCache,
    AgentReads,
    Answerer,
    AnswerProgress,
    CandidateJudge,
    ChunkRepository,
    DefaultVersions,
    Explorer,
    HypotheticalAnswerCache,
    HypotheticalAnswers,
    InstructionFiles,
    LibraryModes,
    ModelRoles,
    NativeHybrid,
    NativeRerank,
    Reranker,
    RetrievalPipeline,
    SearchableVersions,
    SearchIndex,
    SearchTracer,
    VectorIndex,
    VersionArticles,
)
from exactdocs.retrieval.use_cases._agentic import caller_audience, model_markdown, model_text
from exactdocs.retrieval.use_cases._answering import LibrariesScope, VersionBrowser
from exactdocs.retrieval.use_cases._caches import NoAgentAnswerCache
from exactdocs.retrieval.use_cases._embedding import (
    ConfiguredEmbedding,
    EmbeddingRuns,
)
from exactdocs.retrieval.use_cases._modes import ModePolicy, pick_reranker
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._results import (
    chunks_of,
    grouped,
    leading_hit,
    reorder,
    weak_match,
)
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs.retrieval.use_cases._tracing import UnrecordedAgentReads, UntracedSearches
from exactdocs_kernel import Clock, SystemClock, inside

logger = logging.getLogger(__package__)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalModes:
    """Picks the mode of a search and runs its pipeline (RET-06, MCP-05).

    The mode is the call's, else the account's own, else the library's, else the instance's, else
    the best one that can run, each only when it can run and the account searching may use it
    (#731): a mode can run when a pipeline is registered for it and the model roles it needs are
    configured. Roles, library settings and mode rules are read at every search, so changes
    count at once.
    """

    pipelines: Mapping[RetrievalMode, RetrievalPipeline]
    """The pipeline of each mode this build can run; BM25 always."""
    roles: ModelRoles
    """Which model roles are configured, asked at every search."""
    library_modes: LibraryModes
    """Each library's own mode."""
    instance_mode: RetrievalMode | None = None
    """The operator's default for every library (``EXACTDOCS_AI__MODE``)."""
    vectors: VectorIndex | None = None
    """The vector store the hybrid modes search; asked whether it can load only once an
    embedding model is configured. Without one, nothing is checked (pipelines decide)."""
    reranking: Reranking | None = None
    """Reorders the best candidates when a reranker is configured; none: nothing is reranked."""
    rerank_with: RerankWith = RerankWith.CROSS_ENCODER
    """What reranks the searches of libraries without their own choice, when a library has both
    a cross-encoder and a judge (``EXACTDOCS_AI__RERANK_WITH``); the judge reranks only when
    chosen (``pick_reranker``)."""

    def reranker_of(self, roles: Collection[ModelRole], ai: LibraryAi) -> RerankWith | None:
        """Say what reranks a library's searches now.

        Args:
            roles: The roles configured for the library now.
            ai: The library's overrides.

        Returns:
            The cross-encoder, the judge, or ``None`` when nothing reranks (no reranking here, or
            neither is configured).
        """
        if self.reranking is None:
            return None
        return pick_reranker(roles, ai.rerank_with or self.rerank_with)

    def rerank_top_n(self, ai: LibraryAi) -> int:
        """Say how many candidates a library's searches rerank.

        Args:
            ai: The library's overrides.

        Returns:
            Its own number, else the instance's.
        """
        limits = self.reranking.limits if self.reranking is not None else RerankLimits()
        return ai.rerank_top_n or limits.top_n

    embedded: EmbeddingRuns | None = None
    """Which versions the configured embedding model has embedded: a mode that searches vectors
    answers BM25 (``embedding_in_progress``) for a version its space does not cover yet."""
    spend: AiSpend | None = None
    """The budgets and the LLM search rate limit; without it no step is ever skipped for them."""
    chunks: ChunkRepository | None = None
    """Reads the chunks a mode other than ``bm25`` found, to keep those holding the query's quoted
    phrases (#695); without it, only the full-text index applies them."""
    policy: ModePolicy = field(default_factory=ModePolicy)
    """The mode rules and the accounts' own modes (#731); by default nothing limits anyone."""

    async def for_caller(self, library: str | None, ai: LibraryAi | None = None) -> ModeRegistry:
        """Say which modes the account of the current request may name for a library's searches.

        Args:
            library: The library, any letter case; ``None`` for the instance.
            ai: The library's overrides; ``None``: the stored.

        Returns:
            ``registry`` limited to what the account's mode rules allow.
        """
        return replace(await self.registry(library, ai), allowed=await self.policy.allowed())

    providers: AiProviders | None = None
    """Names the model of each role, for the result's ``retrieval`` (#730); without it a result
    names its steps and no model."""

    def model_names(self, roles: Collection[ModelRole], ai: LibraryAi) -> dict[ModelRole, str]:
        """Name the model each of ``roles`` uses under a library's overrides; no I/O.

        Args:
            roles: The roles configured now.
            ai: The library's overrides (the defaults outside any library).

        Returns:
            The model of each role, as its provider spells it (no profile name).
        """
        if self.providers is None:
            return {}
        bindings = self.providers.without_stored_thinking(ai)
        return {role: b.ref.model for role in roles if (b := bindings.get(role)) is not None}

    async def registry(self, library: str | None, ai: LibraryAi | None = None) -> ModeRegistry:
        """Say which modes can run now for a library's searches.

        Args:
            library: Library ID or ``None`` for the instance.
            ai: The library's overrides as they are about to be stored; ``None``: the stored.

        Returns:
            The registry of the library's configured roles, the registered pipelines and
            whether the vector store can search.
        """
        roles = await self.roles.configured(library, ai)
        vector_store = True
        if ModelRole.EMBEDDING in roles and self.vectors is not None:
            vector_store = await self.vectors.available()
        return ModeRegistry(
            roles=roles, pipelines=frozenset(self.pipelines), vector_store=vector_store
        )

    async def choose(
        self, *, asked: str | None, library: str, caller: str | None = None
    ) -> ModeChoice:
        """Pick the mode of a search of ``library``.

        Args:
            asked: The mode the call names, if any.
            library: The library searched, any letter case.
            caller: The account searching, for its own default mode; ``None`` for a stdio MCP
                process.

        Returns:
            The mode, whether to rerank and how many candidates, and why a setting was
            skipped. A call that names a mode that cannot run now fails with
            ``UnavailableModeError``, one the account may not use with ``ModeNotAllowedError``.
        """
        ai = await self.library_modes.ai_of(library)  # read once per search
        registry = await self.for_caller(library, ai)
        if asked is not None:  # checked first: no setting matters then
            choice = registry.choose(asked=asked, library=None, instance=None)
        else:
            choice = registry.choose(
                asked=None,
                account=await self.policy.own(caller),
                library=await self.library_modes.mode_of(library),
                instance=self.instance_mode,
            )
        reranker = self.reranker_of(registry.roles, ai)
        choice = replace(
            choice,
            library_ai=ai,
            rerank=reranker is not None,
            reranker=reranker,
            models=self.model_names(registry.roles, ai),
        )
        if reranker is None:
            return choice
        return replace(choice, rerank_top_n=self.rerank_top_n(ai))

    async def run(
        self,
        choice: ModeChoice,
        version: SearchableVersion,
        query: str,
        tag_filter: TagFilter,
        limit: int,
        *,
        search: str = SEARCH_DOCS,
    ) -> PipelineAnswer:
        """Run the chosen mode's pipeline on one version.

        With reranking, the pipeline is asked for the reranker's top N when that is more than
        ``limit``: the caller reranks them (``rerank``), then keeps ``limit`` (``cut``).

        Args:
            choice: The mode picked by ``choose``.
            version: The exact version searched.
            query: The query text.
            tag_filter: Which chunks may be returned.
            limit: How many hits the caller shows at most.
            search: The search it runs in, which names the spans of the pipeline's stages.

        Returns:
            The pipeline's answer; the choice's fallback reason unless the pipeline gave one
            (``within_budget`` sets ``llm_budget_reached`` or ``llm_rate_limited`` on it when a
            limit skipped the LLM step or the rerank). A mode that searches vectors
            answers BM25 with ``embedding_in_progress`` while the configured model has not
            embedded every chunk of the version (never two models' vectors in one search). An
            agentic run that stops (``AgentStoppedError``) is answered by the best mode without an
            LLM step, with the agent's reason (``agent_limit_reached``, ``agent_failed``...).
            A query that quotes a phrase gets only chunks that hold it, in every mode (#695): the
            full-text index keeps them in ``bm25``; the other modes' hits are filtered here, those
            that search vectors from a deeper ranking (``PHRASE_POOL``), so the answer can hold
            fewer hits than asked for.
        """
        depth = choice.depth(limit)
        phrases = QuotedPhrases.of(query) if self.chunks is not None else QuotedPhrases()
        pool = max(depth, PHRASE_POOL) if phrases and choice.mode.needs_vectors else depth
        request = PipelineRequest(
            version=version,
            query=query,
            tag_filter=tag_filter,
            limit=pool,
            rerank=choice.rerank,
            search=search,
            caller=choice.caller,
            library_ai=choice.library_ai,
            hypothesis=choice.hypothesis,
            agent_cache=choice.agent_cache,
        )
        if choice.mode.needs_vectors and self.embedded is not None:
            found = await self.embedded.search_space(version.manifest_id)
            if not found.searchable:
                answer = (await self.pipelines[RetrievalMode.BM25].run(request)).cut(depth)
                return replace(answer, fallback_reason=FallbackReason.EMBEDDING_IN_PROGRESS)
            request = replace(request, space=found.space)
        try:
            answer = await self.pipelines[choice.mode].run(request)
        except AgentStoppedError as stopped:
            # The agent ended without an answer: the best mode without an LLM step answers, with
            # the agent's reason first (it is why the asked mode did not answer).
            reason = FallbackReason(stopped.reason)
            cheaper = await self.run(
                choice.without_llm(reason), version, query, tag_filter, limit, search=search
            )
            return replace(cheaper, fallback_reason=reason)
        if phrases:
            answer = await self._holding(version, answer, phrases, depth)
        if answer.fallback_reason is None and choice.fallback_reason is not None:
            return replace(answer, fallback_reason=choice.fallback_reason)
        return answer

    async def _holding(
        self, version: SearchableVersion, answer: PipelineAnswer, phrases: QuotedPhrases, depth: int
    ) -> PipelineAnswer:
        """Keep the hits that hold every quoted phrase; a ``bm25`` answer holds them already.

        Args:
            version: The version searched: chunks come from its manifest only.
            answer: The pipeline's answer.
            phrases: The query's quoted phrases.
            depth: How many hits the caller takes at most (``ModeChoice.depth``).

        Returns:
            At most ``depth`` hits whose chunk holds every phrase, best first, complete only when
            the answer was and nothing was cut; ``candidates`` counts the hits that hold them and
            ``reranked`` those of the kept ones a native reranker reordered (the first
            ``reranked`` hits of the answer).
        """
        if answer.mode is RetrievalMode.BM25 or self.chunks is None or not answer.hits:
            return answer.cut(depth)
        stored = await chunks_of(self.chunks, version, answer, {})
        held = [
            (position, hit)
            for position, hit in enumerate(answer.hits)
            if (chunk := stored.get(hit.chunk_id)) is not None
            and phrases.held_by(chunk.chunk.heading_path, chunk.chunk.content)
        ]
        kept = held[:depth]
        return replace(
            answer,
            hits=tuple(hit for _, hit in kept),
            candidates=len(held),
            reranked=sum(1 for position, _ in kept if position < answer.reranked),
            complete=answer.complete and len(held) <= depth,
        )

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
            return await _judge_within_budget(self.spend, choice, who, own, counted=counted)
        if choice.rerank and (self.spend.budgets.limits or own):  # no limit: no need for its kind
            choice = await self._with_reranker_profile(choice, who.library)
            if (
                choice.rerank
                and _paid_rerank(choice)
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
                return _fallen_back(answer, found), {}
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


def _paid_rerank(choice: ModeChoice) -> bool:
    """Say whether the search's cross-encoder costs money (any but an in-process one).

    Args:
        choice: The choice, carrying the reranker's profile when it was read.

    Returns:
        False only for a reranker whose profile is ``local``; True when it was not read (there is
        no ``Reranking`` to read it).
    """
    found = choice.reranker_profile
    return found is None or found[1].kind.value not in FREE_PROFILE_KINDS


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
            return await self._judged(version, query, answer, choice, kept, texts), stored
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
        if found is None:  # not read for this search yet (``RetrievalModes.rerank`` reads it)
            found = await self.profile(version.library, choice.library_ai)
            if isinstance(found, FallbackReason):
                return _fallen_back(answer, found)
        ref, profile = found
        timeout = self.limits.timeout_for(profile.kind.value)
        try:
            async with asyncio.timeout(timeout):
                reranker = await self._reranker(ref, profile)
                scores = await _called(reranker, query, texts)
        except TimeoutError:
            logger.warning(
                "the reranker of %s did not answer within %ss: the search keeps its order",
                version.library,
                timeout,
            )
            return _fallen_back(answer, FallbackReason.RERANKER_TIMEOUT)
        except RerankerError as error:
            logger.warning(
                "the reranker of %s failed: %s; the search keeps its order", version.library, error
            )
            return _fallen_back(answer, FallbackReason.RERANKER_FAILED)
        if len(scores) != len(kept) or not all(math.isfinite(score) for score in scores):
            logger.warning(
                "the reranker of %s did not answer one finite score per candidate; the search "
                "keeps its order",
                version.library,
            )
            return _fallen_back(answer, FallbackReason.RERANKER_FAILED)
        return replace(
            answer,
            hits=(*reorder(kept, scores), *answer.hits[len(kept) :]),
            reranked=len(kept),
            weak_match=weak_match(ref.model, max(scores)),
        )

    async def _judged(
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
            return _fallen_back(answer, FallbackReason.RERANKER_FAILED)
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
            return _fallen_back(answer, FallbackReason.RERANKER_TIMEOUT)
        except LlmBudgetReachedError:
            logger.info(
                "a budget stopped the judge of %s: the search keeps its order", version.library
            )
            return _fallen_back(answer, FallbackReason.LLM_BUDGET_REACHED)
        except RerankerError as error:
            logger.warning(
                "the judge of %s failed: %s; the search keeps its order", version.library, error
            )
            return _fallen_back(answer, FallbackReason.RERANKER_FAILED)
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
            reason = f"it failed ({_kind(error)})"
            raise RerankerError(reason) from error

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
            reason = f"its profile could not be read ({_kind(error)})"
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
            reason = f"it could not be built ({_kind(error)})"
            raise RerankerError(reason) from error


async def _called(reranker: Reranker, query: str, texts: Sequence[str]) -> Sequence[float]:
    """Call the reranker; whatever it raises becomes a ``RerankerError``.

    An adapter should raise only ``RerankerError``, but an HTTP client closed under a call (its
    profile was edited or deleted meanwhile) raises ``RuntimeError``, and a ``TaskGroup`` wraps
    errors in an ``ExceptionGroup``: none of it may fail the search. Cancellation (the timeout)
    is not an ``Exception`` and passes through.

    Args:
        reranker: The library's reranker.
        query: The query text.
        texts: The candidates' text.

    Returns:
        Its scores.

    Raises:
        RerankerError: The call failed, however; its text names only the kind of failure.
    """
    try:
        return await reranker.rerank(query, texts)
    except RerankerError:
        raise
    except Exception as error:  # a reranker problem never fails a search; re-raised as ours
        reason = f"it failed ({_kind(error)})"
        raise RerankerError(reason) from error


def _kind(error: Exception) -> str:
    """Name what went wrong without its text: the class, or the first one an exception group holds.

    Args:
        error: The error.

    Returns:
        Its class name (``RuntimeError``), never its message.
    """
    while isinstance(error, ExceptionGroup) and error.exceptions:
        first = error.exceptions[0]
        if not isinstance(first, Exception):
            break
        error = first
    return type(error).__name__


def _fallen_back(answer: PipelineAnswer, reason: FallbackReason) -> PipelineAnswer:
    """Keep the answer's order and say why it was not reranked, unless a reason is given already.

    Args:
        answer: The pipeline's answer.
        reason: Why reranking did not happen.

    Returns:
        The answer, not reranked, with the first fallback reason.
    """
    return replace(answer, reranked=0, fallback_reason=answer.fallback_reason or reason)


def _shown_across(
    query: SearchAllQuery, results: Sequence[LibrarySearchResultOut]
) -> list[LibrarySearchResultOut]:
    """Keep the results of a search across libraries that are shown, grouped as asked.

    Args:
        query: The search (its path prefix, limit and grouping).
        results: The ranked results, best first.

    Returns:
        Those under the prefix, at most ``limit``, grouped by library and article when asked.
    """
    shown = [r for r in results if inside(r.article_path, query.path_prefix)][: query.limit]
    if query.group_by is ResultGrouping.ARTICLE:
        return grouped(shown, lambda r: f"{r.library}\n{r.article_path}")
    return shown


def _cross_library_embedding_scopes(caller: str | None) -> tuple[tuple[str, str], ...]:
    """Name the ledger scopes the query embedding of a search across libraries counts to.

    It is made once for every library searched, so it counts to no one library: to the embedding
    budget, the instance and the caller.

    Args:
        caller: The account searching; ``None`` for a stdio MCP process.

    Returns:
        (kind, ID) of each scope.
    """
    scopes = [(SPEND_SCOPE_EMBEDDING, SPEND_INSTANCE_ID), (SPEND_SCOPE_INSTANCE, SPEND_INSTANCE_ID)]
    if caller is not None:
        scopes.append((SPEND_SCOPE_USER, caller))
    return tuple(scopes)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Ranked:
    """A chunk a search across libraries keeps, before its row is read."""

    manifest_id: str
    """The manifest (so the library version) it was found in."""
    chunk_id: ChunkId
    """The chunk."""
    score: float
    """Its score in the mode that answered."""
    bm25_rank: int | None = None
    """Its 1-based rank in the BM25 ranking, if it is there."""
    vector_rank: int | None = None
    """Its 1-based rank in the vector ranking, if it is there."""
    hit: SearchHit | None = None
    """BM25's hit, with its marked snippet; ``None`` when only the vectors found it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Nearest:
    """The vector ranking of a search across libraries, or why there is none."""

    hits: tuple[tuple[str, VectorHit], ...] = ()
    """``(manifest, hit)``, nearest first across the manifests searched."""
    reason: FallbackReason | None = None
    """Why the vectors could not be used; ``None`` when they were."""
    without: tuple[str, ...] = ()
    """Libraries left out of the vector ranking: AI is off for them, or their version is not
    embedded with the configured model yet."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchAllLibrariesUseCase:
    """Implements ``ports.driving.SearchAllLibraries`` (#428: ``bm25``, ``vector``, ``hybrid``).

    BM25 ranks the chunks of every searched default version together in one full-text query. The
    vector modes embed the query once with the instance's embedding model and rank the chunks of
    every searched version its space covers by their distance to it, nearest first across the
    versions (one space, so the distances compare); ``hybrid`` fuses both rankings with reciprocal
    rank fusion. A library with AI off, or whose version the model has not embedded yet, is left
    out of the vector ranking and named in ``libraries_without_vectors``. When the vectors cannot
    be used at all, BM25 answers with the reason, as in a search of one version.
    """

    defaults: DefaultVersions
    """Every library's default version."""
    versions: SearchableVersions
    """Resolves a ``library`` filter to its default version."""
    search: SearchIndex
    """The full-text index, searched over all manifests at once."""
    chunks: ChunkRepository
    """Reads the hits' chunks."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Observes the search and its stages (traces); records nothing by default."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""
    modes: RetrievalModes | None = None
    """The vector store and the embedding model the vector modes search with; without them only
    ``bm25`` runs."""

    async def __call__(
        self, query: SearchAllQuery, *, caller: str | None = None
    ) -> SearchAllResult:
        """Rank the chunks of the chosen default versions together; count the matches per library.

        With libraries chosen, every library is still resolved: the counts stay global, which a
        facet needs.

        Args:
            query: The query, the mode, the libraries, the filters and the limit.
            caller: The account searching (a paid query embedding counts to it); ``None`` for a
                stdio MCP process.

        Returns:
            The results across libraries and the matches per library.
        """
        text = SearchText(value=query.query)
        mode = await self._mode(query.mode, caller)
        libraries = ",".join(query.chosen) or None
        with self.tracer.span(
            SEARCH_ALL, mode=mode.value, query=text.value, library=libraries
        ) as whole:
            result = await self._search(query, text, mode, caller)
            whole.answered_by(result.retrieval.mode.value)
            return result

    def _hybrid(self) -> HybridPipeline | None:
        """Find the pipeline whose vector store and query embedding the vector modes use.

        Returns:
            The ``hybrid`` pipeline, or ``None`` when this build has none (no vector store).
        """
        found = None if self.modes is None else self.modes.pipelines.get(RetrievalMode.HYBRID)
        return found if isinstance(found, HybridPipeline) else None

    async def _mode(self, asked: str | None, caller: str | None) -> RetrievalMode:
        """Check the mode a call asked for; without one, the account's own, else ``bm25``.

        Args:
            asked: The mode as the caller wrote it, if any.
            caller: The account searching, for its own default mode.

        Returns:
            The mode. The account's own mode counts only when it can search across libraries
            now and the account may use it; ``bm25`` answers otherwise, as it does with no mode.

        Raises:
            UnavailableModeError: The mode is unknown, cannot search across libraries
                (``hybrid_hyde``, ``agentic``), or cannot run now (no embedding model, or the
                vector store cannot load).
            ModeNotAllowedError: The account searching may not use the mode.
        """
        policy = ModePolicy() if self.modes is None else self.modes.policy
        own = await policy.own(caller) if asked is None else None
        if asked is None and own is None:
            return RetrievalMode.BM25
        hybrid = self._hybrid()
        configured = None if hybrid is None else await hybrid.runs.configured()
        store = hybrid is not None and await hybrid.vectors.available()
        vectors = configured is not None and store
        limit = await policy.allowed()
        across = [RetrievalMode.BM25, RetrievalMode.VECTOR, RetrievalMode.HYBRID]
        usable = [
            m
            for m in across
            if (vectors or not m.needs_vectors)
            and (limit is None or m in limit or m is RetrievalMode.BM25)
        ]
        available = [m.value for m in usable]
        if asked is None:
            return own if own is not None and own in usable else RetrievalMode.BM25
        try:
            mode = RetrievalMode(asked.strip().lower())
        except ValueError:
            raise UnavailableModeError(asked, available, []) from None
        if mode in usable:
            return mode
        if limit is not None and mode not in limit:
            raise ModeNotAllowedError(asked, available)
        if mode in across:
            missing = [ModelRole.EMBEDDING.value] if configured is None else []
            raise UnavailableModeError(asked, available, missing, vector_store=store)
        raise UnavailableModeError(asked, available, [])

    async def _scope(
        self, query: SearchAllQuery, mode: RetrievalMode
    ) -> tuple[dict[str, SearchableVersion], dict[str, SearchableVersion], int]:
        """Resolve the default versions searched and counted.

        Args:
            query: The search as asked.
            mode: The mode it runs in.

        Returns:
            The versions ranked (the chosen libraries', or every readable one's), the versions
            counted (every readable one's, the chosen ones included), by manifest, and how many
            readable libraries were left out because there are too many.
        """
        with self.tracer.span(f"{SEARCH_ALL}.versions", mode=mode.value):
            return await _default_versions(
                self.defaults, self.versions, self.access, query.chosen, MAX_SEARCHED_LIBRARIES
            )

    async def _nearest(
        self,
        scope: Mapping[str, SearchableVersion],
        text: str,
        tag_filter: TagFilter,
        depth: int,
        *,
        mode: RetrievalMode,
        caller: str | None,
    ) -> _Nearest:
        """Embed the query once and rank the covered versions' chunks by their vectors.

        Args:
            scope: The versions searched, by manifest.
            text: The query.
            tag_filter: Which chunks may be returned.
            depth: How many chunks at most.
            mode: The mode searching, which labels the embedding's span.
            caller: The account searching.

        Returns:
            The nearest chunks across the versions, or why the vectors cannot be used, and the
            libraries left out.
        """
        hybrid = self._hybrid()
        if hybrid is None:
            return _Nearest(reason=FallbackReason.VECTOR_STORE_UNAVAILABLE)
        configured = await hybrid.runs.configured()
        if configured is None:
            return _Nearest(reason=FallbackReason.EMBEDDING_UNAVAILABLE)
        space = await hybrid.runs.space(configured.target)
        covered, left_out = await _covered(hybrid.runs, space, scope)
        if space is None or not covered:
            return _Nearest(reason=FallbackReason.EMBEDDING_IN_PROGRESS, without=left_out)
        scopes = _cross_library_embedding_scopes(caller)
        vector = await hybrid.query_vector(space, text, mode=mode, scopes=scopes, search=SEARCH_ALL)
        if isinstance(vector, FallbackReason):
            return _Nearest(reason=vector, without=left_out)
        found = await _nearest_in(hybrid.vectors, space.id, covered, vector, tag_filter, depth)
        if isinstance(found, FallbackReason):
            return _Nearest(reason=found, without=left_out)
        found.sort(key=lambda p: (p[1].distance, scope[p[0]].library, p[1].chunk_id))
        return _Nearest(hits=tuple(found[:depth]), without=left_out)

    async def _search(
        self, query: SearchAllQuery, text: SearchText, mode: RetrievalMode, caller: str | None
    ) -> SearchAllResult:
        """Resolve the default versions, rank and count, then load the shown chunks.

        Args:
            query: The search as asked.
            text: Its validated query text.
            mode: The mode asked for.
            caller: The account searching.

        Returns:
            The results across the libraries, with a facet per library.
        """
        tag_filter = TagFilter(tags=tuple(query.tags), match=query.tags_match)
        scope, searched, omitted = await self._scope(query, mode)
        # A prefix narrows a deeper ranking, as in a search of one version; so do quoted phrases
        # where the vectors rank (BM25 keeps only the chunks that hold them already).
        limit = max(query.limit, PATH_PREFIX_POOL) if query.path_prefix else query.limit
        if mode.needs_vectors and QuotedPhrases.of(text.value):
            limit = max(limit, PHRASE_POOL)
        near = _Nearest()
        if mode.needs_vectors:
            depth = limit + 1 if mode is RetrievalMode.VECTOR else RRF_DEPTH
            with self.tracer.span(f"{SEARCH_ALL}.vectors", mode=mode.value):
                near = await self._nearest(
                    scope, text.value, tag_filter, depth, mode=mode, caller=caller
                )
        answered = RetrievalMode.BM25 if near.reason is not None else mode
        # One more than is kept tells whether the answer was cut short.
        bm25_depth = (max(RRF_DEPTH, limit) if answered is RetrievalMode.HYBRID else limit) + 1
        with self.tracer.span(f"{SEARCH_ALL}.rank", mode=answered.value):
            found_hits, counts = await asyncio.gather(
                self._bm25(answered, scope, text.value, tag_filter, bm25_depth),
                self.search.count_many(list(searched), text.value, tag_filter),
            )
        ranked, candidates, complete = _ranked_across(answered, found_hits, near, limit)
        results = await self._results(ranked, scope, text.value, answered)
        return SearchAllResult(
            retrieval=self._report(query, mode, answered, near.reason),
            coverage=_coverage_across(
                query, results, candidates - (len(ranked) - len(results)), complete=complete
            ),
            libraries_searched=len(searched),
            libraries_omitted=omitted,
            libraries_without_vectors=list(near.without),
            libraries=_facets(counts, searched),
            results=_shown_across(query, results),
        )

    def _report(
        self,
        query: SearchAllQuery,
        mode: RetrievalMode,
        answered: RetrievalMode,
        reason: FallbackReason | None,
    ) -> RetrievalOut:
        """Say how the search ran: the mode, who chose it and the embedding model, if it ran.

        Args:
            query: The search as asked.
            mode: The mode it set out to run.
            answered: The mode that answered.
            reason: Why BM25 answered instead, if it did.

        Returns:
            The result's ``retrieval``.
        """
        embedding = {ModelRole.EMBEDDING}  # the one model a search across libraries can use
        choice = ModeChoice(
            mode=mode,
            rerank=False,
            # Without a mode in the call, only the account's own makes it anything but BM25.
            source=ModeSource.CALL
            if query.mode
            else ModeSource.DEFAULT
            if mode is RetrievalMode.BM25
            else ModeSource.ACCOUNT,
            models={} if self.modes is None else self.modes.model_names(embedding, LibraryAi()),
        )
        return RetrievalOut.of(choice, answered, reason=reason)

    async def _bm25(
        self,
        mode: RetrievalMode,
        scope: Mapping[str, SearchableVersion],
        text: str,
        tag_filter: TagFilter,
        depth: int,
    ) -> Sequence[ManifestHit]:
        """Rank the scope's chunks with BM25, unless the mode answering has no BM25 ranking.

        Args:
            mode: The mode answering.
            scope: The versions searched, by manifest.
            text: The query.
            tag_filter: Which chunks may be returned.
            depth: How many hits at most.

        Returns:
            The hits, best first; none for ``vector``.
        """
        if mode is RetrievalMode.VECTOR:
            return ()
        return await self.search.search_many(list(scope), text, tag_filter, depth)

    async def _results(
        self,
        ranked: Sequence[_Ranked],
        scope: Mapping[str, SearchableVersion],
        text: str,
        mode: RetrievalMode,
    ) -> list[LibrarySearchResultOut]:
        """Read the kept chunks and build their results.

        Args:
            ranked: The chunks kept, best first.
            scope: The versions searched, by manifest.
            text: The query, whose terms mark the snippets of chunks only the vectors found.
            mode: The mode answering.

        Returns:
            The results; a chunk gone since the search (its manifest was collected) leaves none,
            nor does one only the vectors found that lacks a quoted phrase of the query (#695).
        """
        phrases = QuotedPhrases.of(text)
        wanted: dict[str, list[ChunkId]] = {}
        for entry in ranked:
            wanted.setdefault(entry.manifest_id, []).append(entry.chunk_id)
        with self.tracer.span(f"{SEARCH_ALL}.chunks", mode=mode.value):
            stored = await self.chunks.get_across(wanted)
        terms = search_terms(text)
        results = []
        for entry in ranked:
            chunk = stored.get((entry.manifest_id, entry.chunk_id))
            if chunk is None:
                continue
            if entry.hit is None and not phrases.held_by(
                chunk.chunk.heading_path, chunk.chunk.content
            ):
                continue  # the index's hits hold the phrases (SearchIndex): the vectors' are read
            hit = entry.hit or leading_hit(entry.chunk_id, entry.score, chunk.chunk.content, terms)
            hit = replace(
                hit, score=entry.score, bm25_rank=entry.bm25_rank, vector_rank=entry.vector_rank
            )
            results.append(LibrarySearchResultOut.of(scope[entry.manifest_id], chunk, hit))
        return results


async def _default_versions(
    defaults: DefaultVersions,
    versions: SearchableVersions,
    access: AccessPolicy,
    chosen: Sequence[str],
    cap: int,
) -> tuple[dict[str, SearchableVersion], dict[str, SearchableVersion], int]:
    """Resolve the default versions a search or an answer across libraries reads.

    Args:
        defaults: Every library's default version.
        versions: Resolves a chosen library to its default version.
        access: What the caller may read (library roles and the API token's scope).
        chosen: The libraries chosen; none for every readable one.
        cap: The most readable libraries taken when none is chosen.

    Returns:
        The versions read (the chosen libraries', or the first ``cap`` readable ones), every
        readable version (the first ``cap``, and the chosen ones), by manifest, and how many
        readable libraries were left out of the latter.

    Raises:
        VersionNotIndexedError: A chosen library has no default version the caller may read.
    """
    every = await defaults.all()
    allowed = await access.readable([v.library for v in every])
    readable = [v for v in every if v.library.casefold() in allowed]
    searched = {v.manifest_id: v for v in readable[:cap]}
    omitted = len(readable) - len(searched)
    if not chosen:
        return searched, searched, omitted
    scope: dict[str, SearchableVersion] = {}
    for library in chosen:
        only = await versions.find(library, None)
        if only is None or only.library.casefold() not in allowed:
            raise VersionNotIndexedError(library, "(default version)")
        if only.manifest_id not in searched:  # beyond the cap: read, so no longer omitted
            searched[only.manifest_id] = only
            omitted -= 1
        scope[only.manifest_id] = only
    return scope, searched, omitted


def _facets(
    counts: Mapping[str, int], searched: Mapping[str, SearchableVersion]
) -> list[LibraryFacetOut]:
    """Count the matches of each searched library, most first.

    Args:
        counts: BM25 matches by manifest.
        searched: The versions counted, by manifest.

    Returns:
        A facet per library with at least one match.
    """
    return sorted(
        (
            LibraryFacetOut(
                library=searched[m].library,
                version=searched[m].version,
                commit_sha=searched[m].commit_sha,
                matches=n,
            )
            for m, n in counts.items()
            if m in searched and n > 0
        ),
        key=lambda f: (-f.matches, f.library),
    )


async def _nearest_in(
    vectors: VectorIndex,
    space: EmbeddingSpaceId,
    manifests: Sequence[str],
    vector: Sequence[float],
    tag_filter: TagFilter,
    depth: int,
) -> list[tuple[str, VectorHit]] | FallbackReason:
    """Find each manifest's chunks nearest to a query vector.

    Args:
        vectors: The vector store.
        space: The space searched.
        manifests: The manifests searched.
        vector: The query's vector.
        tag_filter: Which chunks may be returned.
        depth: How many chunks of each manifest at most.

    Returns:
        ``(manifest, hit)`` of every chunk found, in no particular order, or why the store could
        not search.
    """
    try:
        return [
            (manifest, hit)
            for manifest in manifests
            for hit in await vectors.nearest(space, manifest, vector, tag_filter, depth)
        ]
    except UnknownEmbeddingSpaceError, RetiredEmbeddingSpaceError:
        return FallbackReason.EMBEDDING_IN_PROGRESS  # retired by a switch of models meanwhile
    except VectorStoreUnavailableError:
        return FallbackReason.VECTOR_STORE_UNAVAILABLE
    except VectorDimensionError, InvalidVectorError:
        return FallbackReason.EMBEDDING_UNAVAILABLE


async def _covered(
    runs: EmbeddingRuns, space: EmbeddingSpace | None, scope: Mapping[str, SearchableVersion]
) -> tuple[list[str], tuple[str, ...]]:
    """Split the versions searched into those the vectors can rank and the libraries left out.

    Args:
        runs: The embedding model and which versions its space covers.
        space: The configured model's space, if it has one.
        scope: The versions searched, by manifest.

    Returns:
        The manifests with AI on that the space covers, and the libraries of the others, sorted.
    """
    covered: list[str] = []
    without: list[str] = []
    for manifest, version in scope.items():
        ai = await runs.providers.library_modes.ai_of(version.library)
        if ai.enabled and space is not None and await runs.covers(space, manifest):
            covered.append(manifest)
        else:
            without.append(version.library)
    return covered, tuple(sorted(without))


def _coverage_across(
    query: SearchAllQuery,
    results: Sequence[LibrarySearchResultOut],
    candidates: int,
    *,
    complete: bool,
) -> CoverageOut:
    """Say how much a search across libraries looked at, once its ``path_prefix`` is applied.

    Args:
        query: The search, with its limit and prefix.
        results: The chunks read from the ranking, best first, before the prefix.
        candidates: Matching chunks looked at (their chunks still there).
        complete: Whether the ranking held every match.

    Returns:
        The coverage, complete only when the ranking held every match and they all fit the
        limit: a prefix or a quoted phrase ranks deeper than the limit (#695). With a prefix,
        the matches inside it.
    """
    if not query.path_prefix:
        complete = complete and len(results) <= query.limit
        return CoverageOut(candidates=candidates, reranked=0, complete=complete)
    kept = sum(1 for r in results if inside(r.article_path, query.path_prefix))
    return CoverageOut(candidates=kept, reranked=0, complete=complete and kept <= query.limit)


def _ranked_across(
    mode: RetrievalMode, found: Sequence[ManifestHit], near: _Nearest, limit: int
) -> tuple[list[_Ranked], int, bool]:
    """Keep the best ``limit`` chunks of a search across libraries, in the mode answering.

    Args:
        mode: The mode answering.
        found: BM25's hits, best first (none for ``vector``); one more than kept when cut short.
        near: The vector ranking (for ``vector`` and ``hybrid``).
        limit: How many to keep.

    Returns:
        The kept chunks, best first; how many candidates were looked at; and whether nothing
        more matched.
    """
    match mode:
        case RetrievalMode.VECTOR:
            kept = [
                _Ranked(
                    manifest_id=m, chunk_id=h.chunk_id, score=1.0 - h.distance, vector_rank=rank
                )
                for rank, (m, h) in enumerate(near.hits[:limit], start=1)
            ]
            return kept, len(near.hits), len(near.hits) <= limit
        case RetrievalMode.HYBRID:
            by_key = {(f.manifest_id, f.hit.chunk_id): f.hit for f in found}
            fused = convex_fusion_across_manifests(
                [((f.manifest_id, f.hit.chunk_id), f.hit.score) for f in found[:RRF_DEPTH]],
                [((m, h.chunk_id), 1.0 - h.distance) for m, h in near.hits],
            )
            kept = [
                _Ranked(
                    manifest_id=f.manifest_id,
                    chunk_id=f.chunk_id,
                    score=f.score,
                    bm25_rank=f.bm25_rank,
                    vector_rank=f.vector_rank,
                    hit=by_key.get((f.manifest_id, f.chunk_id)),
                )
                for f in fused[:limit]
            ]
            cut = len(found) > RRF_DEPTH or len(near.hits) >= RRF_DEPTH
            return kept, len(fused), not cut and len(fused) <= limit
        case _:
            kept = [
                _Ranked(
                    manifest_id=f.manifest_id,
                    chunk_id=f.hit.chunk_id,
                    score=f.hit.score,
                    bm25_rank=rank,
                    hit=f.hit,
                )
                for rank, f in enumerate(found[:limit], start=1)
            ]
            return kept, len(found), len(found) <= limit


@dataclass(frozen=True, slots=True, kw_only=True)
class PruneHypothesesUseCase:
    """Implements ``ports.driving.PruneHypotheses``.

    Deletes HyDE's answers older than ``ttl``, and those of an ``llm`` model no longer
    configured (neither the instance's nor any library's override, or its profile is gone).
    Also the agentic answer cache's (``answers``): those older than ``answers_ttl``, of an
    ``llm`` model no longer configured, or compared in another space than the configured
    embedding model's (``caching.similarity_space``); every one while the cache is off
    (``caching`` is ``None``: ``enabled = false``, or no secret key).
    """

    hypotheses: HypotheticalAnswerCache
    """HyDE's cached answers."""
    providers: AiProviders
    """Names the ``llm`` models still configured."""
    clock: Clock
    """Decides the TTL's cutoff."""
    ttl: timedelta = timedelta(days=HYDE_CACHE_TTL_DAYS)
    """How long a cached hypothetical answer is kept (``[ai.hyde] cache_ttl``)."""
    caching: AgentAnswerCaching | None = None
    """Looks up and stores agentic answers; ``None``: the cache is off."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answers stored, pruned whether the cache is on or off."""
    answers_ttl: timedelta = timedelta(days=DEFAULT_AGENT_CACHE_TTL_DAYS)
    """How long a cached agentic answer is kept (``[ai.agentic_cache] ttl``)."""

    async def __call__(self) -> PrunedHypothesesOut:
        """Prune the caches.

        Returns:
            How many answers were deleted, of each cache.
        """
        kept = await _llm_models(self.providers)
        now = self.clock.now()
        deleted = await self.hypotheses.prune(now - self.ttl, kept)
        if deleted:
            logger.info("pruned %d cached hypothetical answers", deleted)
        if self.caching is None:  # off: none of its answers is kept
            answers = await self.answers.prune(now, (), "")
        else:
            space = await self.caching.similarity_space()
            answers = await self.answers.prune(now - self.answers_ttl, kept, space)
        if answers:
            logger.info("pruned %d cached agentic answers", answers)
        return PrunedHypothesesOut(deleted=deleted, agentic_answers=answers)


async def _llm_models(providers: AiProviders) -> set[str]:
    """Name the ``llm`` models a HyDE search may use now.

    Args:
        providers: The profiles, the instance's roles and the libraries' overrides.

    Returns:
        The instance's and every library override's ``<profile>:<model>`` whose profile exists.
    """
    refs = set(await providers.library_modes.llm_overrides())
    if (instance := providers.roles.explicit(ModelRole.LLM)) is not None:
        refs.add(str(instance))
    return {r for r in refs if await providers.profile(ModelRef.parse(r).profile) is not None}


def _query_embedding_scopes(request: PipelineRequest) -> tuple[tuple[str, str], ...]:
    """Name the ledger scopes a search's query embedding counts to.

    An embedding (the embedding budget's scope) made for a search (the instance's, the library's
    and the caller's scopes, as a rerank's), so every budget it may exhaust is checked.

    Args:
        request: The search.

    Returns:
        (kind, ID) of each scope, each once.
    """
    caller = AiCaller(library=request.version.library.casefold(), user=request.caller)
    return tuple(dict.fromkeys([*caller.embedding_scopes(), *caller.scopes()]))


def _bm25_answer(
    found: Sequence[SearchHit], limit: int, reason: FallbackReason | None
) -> PipelineAnswer:
    """Answer with the BM25 half alone.

    Args:
        found: BM25's hits, best first (more than ``limit`` tells the answer was cut short).
        limit: How many hits to return at most.
        reason: Why the vectors were not used.

    Returns:
        A ``bm25`` answer.
    """
    return PipelineAnswer(
        mode=RetrievalMode.BM25,
        hits=tuple(found[:limit]),
        candidates=len(found),
        reranked=0,
        complete=len(found) <= limit,
        fallback_reason=reason,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class HybridPipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``hybrid`` (RET-01): BM25 and vectors.

    The best ``RRF_DEPTH`` chunks of each half, both scoped to the version's manifest, are fused by
    a convex combination of their scores, each scaled to 0..1 (``convex_fusion``, #745), so exact
    identifiers BM25 finds stay near the top and paraphrases only the vectors find come in. The
    vector half always runs, also when BM25 matches nothing (a synonym the docs never use): there is
    no similarity floor, so a hybrid answer holds the nearest chunks of the version that pass the
    tag filter. The vectors are those of ``request.space``, the space the gate checked covers the
    version, and the query is embedded by the configured model, which must be the one that made that
    space. When the vectors cannot be used the search still answers, with BM25 and a
    ``fallback_reason``: ``embedding_in_progress`` while the space does not match the configured
    model (a switch of models), ``embedding_unavailable`` when the model failed, timed out or could
    not be built (an unopenable key), and ``vector_store_unavailable`` when the store cannot search.
    Cancellation still propagates. Nothing of a library with AI off is sent.
    """

    search: SearchIndex
    """The full-text half."""
    vectors: VectorIndex
    """The vector half."""
    chunks: ChunkRepository
    """Gives the text of chunks only the vectors found, for their snippets."""
    runs: EmbeddingRuns
    """The configured embedding model, which embeds the query."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the query's embedding (``<search>.embed_query``), without the query text."""
    timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds to wait for the query's embedding before answering with BM25."""
    native: NativeHybrid | None = None
    """An external vector backend that fuses keyword and vector search itself (#352); it then
    ranks instead of ``convex_fusion``. ``None``: the two halves are fused here."""
    reranks: NativeRerank | None = None
    """The same backend when it also reranks with a ranker of its own (#473, Azure AI Search's
    semantic ranker): a search that asks for reranking (``request.rerank``) is then reranked by
    it, and ExactDocs' reranker leaves the answer as it is. ``None``: ExactDocs reranks, if
    anything does."""

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Fuse the BM25 and vector rankings of the version's chunks.

        Args:
            request: What to search; ``space`` is the space to search; with ``rerank``, a
                backend that reranks natively (``reranks``) reranks its hybrid answer.

        Returns:
            The best fused hits, or BM25's with the reason the vectors were not used.
        """
        return await self.fuse(request, embed=request.query, mode=RetrievalMode.HYBRID)

    async def fuse(
        self, request: PipelineRequest, *, embed: str, mode: RetrievalMode
    ) -> PipelineAnswer:
        """Fuse BM25 on the query with the vectors nearest to ``embed``'s embedding.

        HyDE (``HydePipeline``) embeds its hypothetical answer instead of the query; BM25 always
        searches the query itself, so exact identifiers keep their weight.

        Args:
            request: What to search; ``space`` is the space to search.
            embed: The text whose embedding the vector half searches by.
            mode: The mode a fused answer is reported as (``hybrid``, ``hybrid_hyde``).

        Returns:
            The best fused hits, or BM25's with the reason the vectors were not used.
        """
        if self.native is not None:
            return await self._natively(self.native, request, embed, mode)
        manifest = request.version.manifest_id
        # One more than is fused tells whether the BM25 half was cut short.
        depth = max(RRF_DEPTH, request.limit) + 1
        found = await self.search.search(manifest, request.query, request.tag_filter, depth)
        near = await self._nearest_hits(request, embed, mode, RRF_DEPTH)
        if isinstance(near, FallbackReason):
            return _bm25_answer(found, request.limit, near)
        return await self._fused(request, found, near, mode)

    async def _natively(
        self, native: NativeHybrid, request: PipelineRequest, embed: str, mode: RetrievalMode
    ) -> PipelineAnswer:
        """Let the backend rank the query's words and its vector together.

        When the search asks for reranking and the backend reranks natively (``reranks``), it
        also reranks the answer with its own ranker; the answer then says how many hits it
        reordered (``reranked``), and ExactDocs' reranker does not rerank them again. The same
        fallbacks as ``fuse``: BM25 answers, with the reason, when there is no vector (or the
        backend does not answer, ``vector_store_unavailable``).

        Args:
            native: The backend.
            request: What to search; ``space`` is the space to search.
            embed: The text whose embedding is searched by.
            mode: The mode the answer is reported as.

        Returns:
            The backend's hits, or BM25's with the reason the backend was not used.
        """
        manifest = request.version.manifest_id
        space = request.space
        reason: FallbackReason = FallbackReason.EMBEDDING_UNAVAILABLE
        if space is not None:
            vector = await self._query_vector(request, space, embed, mode)
            if not isinstance(vector, FallbackReason):
                terms = tuple(search_terms(request.query))
                query = TextQuery(text=request.query, terms=terms)
                try:
                    ranking = await self._ranked(native, request, space, query, vector)
                except IndexBackendUnavailableError:
                    reason = FallbackReason.VECTOR_STORE_UNAVAILABLE
                else:
                    by_ranker = {h.chunk_id for h in ranking.hits[: ranking.reranked]}
                    ranked = [h for h in ranking.hits if h.manifest_id == manifest]
                    stored = await self.chunks.get_many(manifest, [h.chunk_id for h in ranked])
                    hits = [
                        leading_hit(h.chunk_id, h.score, stored[h.chunk_id].chunk.content, terms)
                        for h in ranked
                        if h.chunk_id in stored
                    ]
                    kept = hits[: request.limit]
                    return PipelineAnswer(
                        mode=mode,
                        hits=tuple(kept),
                        candidates=len(hits),
                        reranked=sum(1 for h in kept if h.chunk_id in by_ranker),
                        complete=len(hits) <= request.limit,
                    )
            else:
                reason = vector
        depth = request.limit + 1
        found = await self.search.search(manifest, request.query, request.tag_filter, depth)
        return _bm25_answer(found, request.limit, reason)

    async def _ranked(
        self,
        native: NativeHybrid,
        request: PipelineRequest,
        space: EmbeddingSpace,
        query: TextQuery,
        vector: Sequence[float],
    ) -> NativeRanking:
        """Ask the backend for its hybrid answer, reranked by it when the search asks for that.

        Args:
            native: The backend.
            request: The search: its version, tag filter, limit and rerank flag.
            space: The space searched.
            query: The query and its terms.
            vector: The query's vector.

        Returns:
            The backend's hits; ``reranked`` 0 unless its own ranker reordered some.
        """
        manifests = [request.version.manifest_id]
        depth = request.limit + 1  # one more tells whether the answer was cut short
        if request.rerank and self.reranks is not None:
            return await self.reranks.hybrid_reranked(
                space, manifests, query, vector, request.tag_filter, depth
            )
        hits = await native.hybrid(space, manifests, query, vector, request.tag_filter, depth)
        return NativeRanking(hits=tuple(hits), reranked=0)

    async def nearest_only(self, request: PipelineRequest) -> PipelineAnswer:
        """Rank the version's chunks by their vectors alone (``vector``): no BM25 half.

        The score is the cosine similarity (1 minus the distance). When the vectors cannot be
        used, BM25 answers with the reason, as ``fuse`` does.

        Args:
            request: What to search; ``space`` is the space to search.

        Returns:
            The nearest chunks, each with its vector rank, or BM25's with the reason.
        """
        near = await self._nearest_hits(
            request, request.query, RetrievalMode.VECTOR, request.limit + 1
        )
        if isinstance(near, FallbackReason):
            depth = request.limit + 1  # one more tells whether the answer was cut short
            found = await self.search.search(
                request.version.manifest_id, request.query, request.tag_filter, depth
            )
            return _bm25_answer(found, request.limit, near)
        kept = near[: request.limit]
        stored = await self.chunks.get_many(request.version.manifest_id, [h.chunk_id for h in kept])
        terms = search_terms(request.query)
        hits = [
            replace(
                leading_hit(h.chunk_id, 1.0 - h.distance, stored[h.chunk_id].chunk.content, terms),
                vector_rank=rank,
            )
            for rank, h in enumerate(kept, start=1)
            if h.chunk_id in stored
        ]
        return PipelineAnswer(
            mode=RetrievalMode.VECTOR,
            hits=tuple(hits),
            candidates=len(near),
            reranked=0,
            complete=len(near) <= request.limit,
        )

    async def _nearest_hits(
        self, request: PipelineRequest, embed: str, mode: RetrievalMode, depth: int
    ) -> Sequence[VectorHit] | FallbackReason:
        """Embed ``embed`` and find the version's chunks whose vectors are nearest to it.

        Args:
            request: The search; its ``space`` is the one searched.
            embed: The text embedded: the query, or HyDE's hypothetical answer.
            mode: The mode searching, which labels the embedding's span.
            depth: How many chunks at most.

        Returns:
            The nearest chunks with their distances, nearest first, or why the vectors cannot be
            used.
        """
        space = request.space
        if space is None:  # no embedding model resolved when the gate looked
            return FallbackReason.EMBEDDING_UNAVAILABLE
        vector = await self._query_vector(request, space, embed, mode)
        if isinstance(vector, FallbackReason):
            return vector
        try:
            near = await self.vectors.nearest(
                space.id, request.version.manifest_id, vector, request.tag_filter, depth
            )
        except UnknownEmbeddingSpaceError, RetiredEmbeddingSpaceError:
            return FallbackReason.EMBEDDING_IN_PROGRESS  # retired by a switch of models meanwhile
        except VectorStoreUnavailableError:
            return FallbackReason.VECTOR_STORE_UNAVAILABLE
        except VectorDimensionError, InvalidVectorError:
            return FallbackReason.EMBEDDING_UNAVAILABLE  # the model answered an unusable vector
        return near

    async def _query_vector(
        self, request: PipelineRequest, space: EmbeddingSpace, embed: str, mode: RetrievalMode
    ) -> tuple[float, ...] | FallbackReason:
        """Embed the query (or HyDE's answer) with the model that made ``space``.

        Args:
            request: The search.
            space: The space searched.
            embed: The text embedded.
            mode: The mode searching.

        Returns:
            The query's vector, or why there is none.
        """
        if not (await self.runs.providers.library_modes.ai_of(request.version.library)).enabled:
            return FallbackReason.MODE_UNAVAILABLE  # AI off: the query is never sent
        return await self.query_vector(
            space, embed, mode=mode, scopes=_query_embedding_scopes(request), search=request.search
        )

    async def query_vector(
        self,
        space: EmbeddingSpace,
        embed: str,
        *,
        mode: RetrievalMode,
        scopes: Sequence[tuple[str, str]],
        search: str,
    ) -> tuple[float, ...] | FallbackReason:
        """Embed a text with the configured model, which must be the one that made ``space``.

        Checked against the budgets of ``scopes`` first (a paid model only), and recorded to them.

        Args:
            space: The space the vector will search.
            embed: The text embedded: the query, or HyDE's hypothetical answer.
            mode: The mode searching, which labels the embedding's span.
            scopes: (kind, ID) of each ledger scope the embedding counts to.
            search: The search it runs in, which names the span.

        Returns:
            The vector, or why there is none.
        """
        configured = await self.runs.configured()
        if configured is None:
            return FallbackReason.EMBEDDING_UNAVAILABLE
        if not configured.target.matches(space.spec):
            return FallbackReason.EMBEDDING_IN_PROGRESS  # the model changed since the gate
        spend = self.runs.spend
        paid = configured.target.profile_kind not in FREE_PROFILE_KINDS
        if spend is not None and paid and await spend.reached(scopes) is not None:
            return FallbackReason.LLM_BUDGET_REACHED  # as a paid rerank over budget (#95)
        try:
            embedded = await self._embedded(search, configured, embed, mode)
        except EmbeddingFailedError, ProviderUnsupportedError, TimeoutError:
            return FallbackReason.EMBEDDING_UNAVAILABLE
        if spend is not None:  # the one record of this call: the use case records no embedding
            await spend.record(
                scopes,
                ref=configured.ref,
                profile_kind=configured.target.profile_kind,
                input_tokens=embedded.input_tokens,
                requests=embedded.requests,
            )
        return (
            embedded.vectors[0]
            if len(embedded.vectors) == 1
            else FallbackReason.EMBEDDING_UNAVAILABLE
        )

    async def _embedded(
        self, search: str, configured: ConfiguredEmbedding, embed: str, mode: RetrievalMode
    ) -> EmbeddedTexts:
        """Embed the query, in its span; ``TimeoutError`` after ``timeout`` seconds.

        Args:
            search: The search it runs in, which names the span.
            configured: The embedding role, which made the space searched.
            embed: The text embedded: the query, or HyDE's hypothetical answer.
            mode: The mode searching, which labels the span.

        Returns:
            The query's vector and usage.

        Raises:
            EmbeddingFailedError: The model failed, or anything else went wrong building or
                calling it (a key the secret box cannot open, an adapter bug); only the error's
                type is kept, never its message, which may echo a request. ``CancelledError`` is
                no ``Exception``, so cancelling a search still propagates.
            ProviderUnsupportedError: This process cannot call the model.
        """
        stage = f"{search}.embed_query"
        with self.tracer.span(stage, mode=mode.value):
            async with asyncio.timeout(self.timeout):
                try:
                    model = await self.runs.model(configured)
                    return await model.embed_query(embed)
                except EmbeddingFailedError, ProviderUnsupportedError:
                    raise
                except Exception as error:  # never a failed search (RET-01)
                    # The class only: the message may echo a request, a key or the query.
                    logger.warning(
                        "%s search answers BM25: the query embedding raised %s",
                        mode.value,
                        type(error).__name__,
                    )
                    raise EmbeddingFailedError(str(configured.ref), type(error).__name__) from error

    async def _fused(
        self,
        request: PipelineRequest,
        found: Sequence[SearchHit],
        near: Sequence[VectorHit],
        mode: RetrievalMode,
    ) -> PipelineAnswer:
        """Fuse the top ``RRF_DEPTH`` of both halves and give each kept chunk its snippet.

        Args:
            request: The search.
            found: The BM25 half, best first; one more than ``RRF_DEPTH`` when it was cut short.
            near: The vector half, nearest first.
            mode: The mode the answer is reported as.

        Returns:
            The fused answer; ``candidates`` counts the chunks of both halves, once each.
        """
        fused = convex_fusion(
            [(h.chunk_id, h.score) for h in found[:RRF_DEPTH]],
            [(h.chunk_id, 1.0 - h.distance) for h in near],
        )
        by_id = {h.chunk_id: h for h in found}
        kept = fused[: request.limit]
        only_vectors = [f.chunk_id for f in kept if f.chunk_id not in by_id]
        stored = (
            await self.chunks.get_many(request.version.manifest_id, only_vectors)
            if only_vectors
            else {}
        )
        terms = search_terms(request.query)
        hits = []
        for rank in kept:
            if (bm25 := by_id.get(rank.chunk_id)) is not None:
                hit = replace(bm25, score=rank.score)
            elif (chunk := stored.get(rank.chunk_id)) is not None:
                hit = leading_hit(rank.chunk_id, rank.score, chunk.chunk.content, terms)
            else:
                continue
            hits.append(replace(hit, bm25_rank=rank.bm25_rank, vector_rank=rank.vector_rank))
        cut = len(found) > RRF_DEPTH or len(near) >= RRF_DEPTH
        return PipelineAnswer(
            mode=mode,
            hits=tuple(hits),
            candidates=len(fused),
            reranked=0,
            complete=not cut and len(fused) <= request.limit,
        )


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


def _tightest(owns: Sequence[Sequence[BudgetLimit]]) -> tuple[BudgetLimit, ...]:
    """Merge several libraries' own budgets into the tightest of each window.

    An answer over several libraries counts to each of them (``AiCaller.also``); the harness
    checks one ``library`` ceiling for all of them, so it gets the tightest.

    Args:
        owns: Each library's own budgets.

    Returns:
        Per window, the lowest US dollar and token ceilings any of them sets.
    """
    merged: list[BudgetLimit] = []
    for window in SpendWindow:
        limits = [limit for own in owns for limit in own if limit.window is window]
        if not limits:
            continue
        usd = [limit.usd_micros for limit in limits if limit.usd_micros is not None]
        tokens = [limit.tokens for limit in limits if limit.tokens is not None]
        merged.append(
            replace(
                limits[0],
                usd_micros=min(usd) if usd else None,
                tokens=min(tokens) if tokens else None,
            )
        )
    return tuple(merged)


def _quoted(quote: str | None, content: str) -> str | None:
    """Keep a quote only when the chunk holds it verbatim.

    Args:
        quote: What the model says it quoted.
        content: The chunk's text.

    Returns:
        The quote, made safe to show and cut at ``MAX_QUOTE_CHARS``; ``None`` when it is blank or
        not in the chunk.
    """
    if quote is None or not (wanted := quote.strip()) or wanted not in content:
        return None
    return model_text(wanted, MAX_QUOTE_CHARS)


def _may_use_agent(allowed: frozenset[RetrievalMode] | None) -> bool:
    """Say whether an account's mode rules let it run the agent.

    Args:
        allowed: The modes the account may use; ``None``: every mode.

    Returns:
        True without a limit, or when ``agentic`` is among the allowed modes.
    """
    return allowed is None or RetrievalMode.AGENTIC in allowed


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAnswerAvailabilityUseCase:
    """Implements ``ports.driving.GetAnswerAvailability``."""

    providers: AiProviders
    """The instance's roles and profiles."""
    answerer: Answerer | None = None
    """Runs the agent; without it no answer can run."""
    bounds: AgentBounds = field(default_factory=AgentBounds)
    """The run's limits."""
    policy: ModePolicy = field(default_factory=ModePolicy)
    """The mode rules: an answer is an agentic search, so it needs the ``agentic`` mode."""

    async def __call__(self) -> AnswerAvailabilityOut:
        """Say whether the instance's ``llm`` role resolves and the caller may use the agent.

        Returns:
            Whether answers can run, why not, and the tool-call limit.
        """
        reason = None
        if self.answerer is None:
            reason = "this build cannot run the agent"
        elif await self.providers.profile_for(ModelRole.LLM, None) is None:
            reason = "no llm role is configured"
        elif not _may_use_agent(await self.policy.allowed()):
            reason = "the agentic mode is not allowed for your account"
        return AnswerAvailabilityOut(
            available=reason is None, reason=reason, max_tool_calls=self.bounds.max_tool_calls
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerQuestionUseCase:
    """Implements ``ports.driving.AnswerQuestion`` (#428): an agent answers from chosen libraries.

    The agent runs on the instance's ``llm`` role (a library's own ``llm`` applies to its own
    searches only) in Code Mode, with the read tools of a ``LibrariesScope``: the default versions
    of the libraries the caller chose and may read, with AI on, under the call's tag filter. It is
    bounded as an agentic search: ``[ai.agentic]`` (tool calls, requests, tokens, the sandbox,
    ``timeout``), the LLM search rate limit (once per answer), and the budgets of the instance, the
    caller and every library read (each is charged the run; the tightest of their own budgets
    applies). Every citation is checked again against its library's version and the tag filter,
    and a quote is kept only when the chunk holds it verbatim. A run that stops returns no answer,
    the reason, and the chunks the agent had read as sources.
    """

    defaults: DefaultVersions
    """Every library's default version."""
    versions: SearchableVersions
    """Resolves a chosen library to its default version."""
    access: AccessPolicy
    """What the caller may read."""
    providers: AiProviders
    """Resolves and builds the ``llm`` role, and each library's AI settings."""
    chunks: ChunkRepository
    """The versions' chunks."""
    search: SearchIndex
    """The BM25 index, the agent's ``search_docs``."""
    spend: AiSpend
    """The ledger, the budgets, the rate limit and the price book."""
    answerer: Answerer | None = None
    """Runs the agent; without it no answer can run."""
    articles: VersionArticles | None = None
    """The versions' articles (``list_articles``)."""
    bounds: AgentBounds = field(default_factory=AgentBounds)
    """The run's limits."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the run, without the question."""
    reads: AgentReads = field(default_factory=UnrecordedAgentReads)
    """The runs' trace: every read the agent made."""
    policy: ModePolicy = field(default_factory=ModePolicy)
    """The mode rules: an answer is an agentic search, so it needs the ``agentic`` mode."""

    async def __call__(
        self,
        query: AnswerQuery,
        *,
        caller: str | None = None,
        progress: AnswerProgress | None = None,
    ) -> AnswerResult:
        """Answer the question from the chosen libraries.

        Args:
            query: The question, the libraries and the filters.
            caller: The account asking.
            progress: Hears each tool call.

        Returns:
            The answer and its sources, or why there is none, with what the run used.

        Raises:
            UnavailableModeError: No ``llm`` role resolves, or this build cannot run the agent.
            ModeNotAllowedError: The caller's mode rules leave out ``agentic``.
        """
        text = SearchText(value=query.question)
        found = await self.providers.profile_for(ModelRole.LLM, None)
        agentic = RetrievalMode.AGENTIC.value
        if self.answerer is None or found is None:
            raise UnavailableModeError(agentic, [], [ModelRole.LLM.value])
        limit = await self.policy.allowed()
        if not _may_use_agent(limit):
            allowed = sorted({RetrievalMode.BM25.value, *(m.value for m in limit or ())})
            raise ModeNotAllowedError(agentic, allowed)
        libraries = ",".join(query.chosen) or None
        with self.tracer.span(
            ANSWER_STAGE, mode=RetrievalMode.AGENTIC.value, query=text.value, library=libraries
        ):
            return await self._answer(query, text.value, found, caller, progress)

    async def _answer(
        self,
        query: AnswerQuery,
        question: str,
        found: tuple[ModelRef, ProviderProfile],
        caller: str | None,
        progress: AnswerProgress | None,
    ) -> AnswerResult:
        """Resolve the scope, check the limits, run the agent and check its sources.

        Args:
            query: The question as asked.
            question: Its validated text.
            found: The ``llm`` role's model and profile.
            caller: The account asking.
            progress: Hears each tool call.

        Returns:
            The result.
        """
        scope, _, omitted = await _default_versions(
            self.defaults, self.versions, self.access, query.chosen, MAX_ANSWER_LIBRARIES
        )
        enabled, without_ai, own = await self._with_ai(scope.values())
        result = AnswerResult(
            answer="",
            sources=[],
            libraries=[AnswerLibraryOut(library=v.library, version=v.version) for v in enabled],
            libraries_without_ai=without_ai,
            libraries_omitted=omitted,
            usage=self._usage(AnswerUsage(), found),
        )
        if not enabled:  # nothing of a library with AI off is ever sent
            return result.model_copy(update={"fallback_reason": FallbackReason.MODE_UNAVAILABLE})
        keys = [v.library.casefold() for v in enabled]
        who = AiCaller(library=keys[0], user=caller, also=tuple(keys[1:]))
        if (reason := await self.spend.llm_step(who, own)) is not None:
            return result.model_copy(update={"fallback_reason": reason})
        browser = self._browser(enabled, TagFilter(tags=tuple(query.tags), match=query.tags_match))
        ref, profile = found
        run = AgentRun(
            question=question,
            limit=query.max_sources,
            bounds=self.bounds,
            budgets=self.spend.budgets.for_library(own),
            # The harness keeps one budget per scope kind and window, so the run itself counts to
            # the first library; the others are charged the same usage once it ends.
            caller=replace(who, also=()),
            price=self.spend.prices.price(ref, profile.kind.value),
        )
        draft = await self._run(found, browser, run, progress)
        if who.also and (draft.usage.requests or draft.usage.input_tokens):
            await self.spend.record(
                [(SPEND_SCOPE_LIBRARY, library) for library in who.also],
                ref=ref,
                profile_kind=profile.kind.value,
                input_tokens=draft.usage.input_tokens,
                output_tokens=draft.usage.output_tokens,
                requests=draft.usage.requests,
            )
        return result.model_copy(
            update={
                "answer": "" if draft.stopped else model_markdown(draft.answer, MAX_ANSWER_CHARS),
                "sources": await self._sources(draft, browser, enabled, query.max_sources),
                "fallback_reason": draft.stopped,
                "usage": self._usage(draft.usage, found),
            }
        )

    async def _with_ai(
        self, versions: Collection[SearchableVersion]
    ) -> tuple[list[SearchableVersion], list[str], tuple[BudgetLimit, ...]]:
        """Keep the versions of libraries with AI on: nothing of the others is ever sent.

        Args:
            versions: The scope's versions.

        Returns:
            The versions kept, the libraries left out, and the tightest of the kept libraries'
            own budgets.
        """
        enabled: list[SearchableVersion] = []
        without_ai: list[str] = []
        owns: list[tuple[BudgetLimit, ...]] = []
        for version in versions:
            ai = await self.providers.library_modes.ai_of(version.library)
            if ai.enabled:
                enabled.append(version)
                owns.append(ai.budgets)
            else:
                without_ai.append(version.library)
        return enabled, without_ai, _tightest(owns)

    def _browser(
        self, versions: Sequence[SearchableVersion], tag_filter: TagFilter
    ) -> LibrariesScope:
        """Build the agent's read tools over the scope.

        Args:
            versions: The versions it may read.
            tag_filter: The call's tag filter.

        Returns:
            The browser.
        """
        return LibrariesScope(
            browsers={
                v.library.casefold(): VersionBrowser(
                    version=v,
                    chunks=self.chunks,
                    search=self.search,
                    articles=self.articles,
                    tag_filter=tag_filter,
                    reads=self.reads,
                    searched_by=ANSWER_STAGE,
                )
                for v in versions
            },
            search=self.search,
            chunks=self.chunks,
            tag_filter=tag_filter,
        )

    async def _run(
        self,
        found: tuple[ModelRef, ProviderProfile],
        browser: LibrariesScope,
        run: AgentRun,
        progress: AnswerProgress | None,
    ) -> AnswerDraft:
        """Build the model and run the agent within ``bounds.timeout``; never raise for it.

        Args:
            found: The ``llm`` role's model and profile.
            browser: The read tools on the scope.
            run: The question, the limits and who pays.
            progress: Hears each tool call.

        Returns:
            The agent's draft; one with ``stopped`` set when it timed out or failed.
        """
        answerer = self.answerer
        if answerer is None:  # checked by the caller; kept for the type checker
            return AnswerDraft(stopped=FallbackReason.MODE_UNAVAILABLE)
        try:
            draft = await self._bounded(answerer, found, browser, run, progress)
        except AgentStoppedError as stopped:
            return AnswerDraft(stopped=FallbackReason(stopped.reason))
        if draft.stopped is not None:
            logger.warning("an agentic answer stopped: %s", draft.stopped.value)
        if draft.rejected:  # the count only: a chunk ID or a library is not logged
            logger.warning("the output guardrail rejected %d citation(s)", draft.rejected)
        return draft

    async def _bounded(
        self,
        answerer: Answerer,
        found: tuple[ModelRef, ProviderProfile],
        browser: LibrariesScope,
        run: AgentRun,
        progress: AnswerProgress | None,
    ) -> AnswerDraft:
        """Build the model and run the agent within ``bounds.timeout``.

        Args:
            answerer: Runs the agent.
            found: The ``llm`` role's model and profile.
            browser: The read tools on the scope.
            run: The question, the limits and who pays.
            progress: Hears each tool call.

        Returns:
            The agent's draft.

        Raises:
            AgentStoppedError: It timed out (``agent_limit_reached``) or failed
                (``agent_failed``); only the error's class is logged.
        """
        ref, profile = found
        try:
            with self.tracer.span(
                f"{ANSWER_STAGE}.{AGENT_STAGE}", mode=RetrievalMode.AGENTIC.value
            ):
                async with asyncio.timeout(self.bounds.timeout):
                    model = await self.providers.factory.chat_model(profile, ref.model)
                    return await answerer.answer(
                        model,
                        browser,
                        run,
                        ledger=self.spend.ledger,
                        clock=self.spend.clock,
                        progress=progress,
                    )
        except TimeoutError as error:
            logger.warning("an agentic answer ran past its time limit")
            reason = FallbackReason.AGENT_LIMIT_REACHED.value
            raise AgentStoppedError(reason, "timeout") from error
        except Exception as error:  # an answer never fails for its agent
            # The class only: the message may echo a request, a key or the question.
            kind_of = type(error).__name__
            logger.warning("an agentic answer failed: %s", kind_of)
            raise AgentStoppedError(FallbackReason.AGENT_FAILED.value, kind_of) from error

    async def _sources(
        self,
        draft: AnswerDraft,
        browser: LibrariesScope,
        versions: Sequence[SearchableVersion],
        limit: int,
    ) -> list[AnswerSourceOut]:
        """Check the citations against the scope again and build the sources.

        Args:
            draft: The agent's draft.
            browser: The read tools, which know the scope and what the agent read.
            versions: The versions of the scope.
            limit: The most sources.

        Returns:
            The cited chunks the scope holds (or, when the run stopped, those it read), in order,
            once each, at most ``limit``.
        """
        cited = (
            [
                AnswerCitation(library=lib, chunk_id=c, quote=None, reason=READ_BEFORE_STOP)
                for lib, c in browser.read
            ]
            if draft.stopped is not None
            else list(draft.citations)
        )
        admitted = await browser.admit([(c.library, c.chunk_id) for c in cited])
        first: dict[tuple[str, str], AnswerCitation] = {}
        for citation in cited:
            if (library := browser.spelled(citation.library)) is not None:
                first.setdefault((library, citation.chunk_id), citation)
        by_library = {v.library: v for v in versions}
        wanted: dict[str, list[ChunkId]] = {}
        for library, chunk_id in admitted[:limit]:
            wanted.setdefault(by_library[library].manifest_id, []).append(ChunkId(chunk_id))
        stored = await self.chunks.get_across(wanted)
        sources = []
        for library, chunk_id in admitted[:limit]:
            version = by_library[library]
            chunk = stored.get((version.manifest_id, ChunkId(chunk_id)))
            if chunk is None:
                continue
            citation = first[library, chunk_id]
            sources.append(
                AnswerSourceOut(
                    library=version.library,
                    version=version.version,
                    commit_sha=version.commit_sha,
                    chunk_id=chunk_id,
                    article_path=chunk.row.article_path,
                    heading_path=list(chunk.chunk.heading_path),
                    anchor=chunk.chunk.anchor,
                    source_url=source_link(version, chunk.row.article_path, chunk.chunk.anchor),
                    quote=_quoted(citation.quote, chunk.chunk.content),
                    reason=model_text(citation.reason, MAX_JUSTIFICATION_CHARS),
                )
            )
        return sources

    def _usage(self, usage: AnswerUsage, found: tuple[ModelRef, ProviderProfile]) -> AnswerUsageOut:
        """Show what a run used, with its cost at the model's price.

        Args:
            usage: What it used.
            found: The ``llm`` role's model and profile.

        Returns:
            The usage, priced when the model has a known price.
        """
        ref, profile = found
        price = self.spend.prices.price(ref, profile.kind.value)
        cost = None
        if price is not None:
            cost = (
                usage.input_tokens * price.input_usd_per_million
                + usage.output_tokens * price.output_usd_per_million
            ) / TOKENS_PER_MILLION
        return AnswerUsageOut(
            requests=usage.requests,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            tool_calls=usage.tool_calls,
            max_tool_calls=self.bounds.max_tool_calls,
            cost_usd=cost,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentAnswerCaching:
    """Answers an agentic search from an earlier answer to a similar question (RET-05, #100).

    Answers are kept per scope (``AgentCacheScope``): the pinned version's manifest, the ``llm``
    model, and a fingerprint of the tag filter, the agent's limits, the cache format and the
    space questions are compared in. A re-sync (a new manifest), another model, filter or
    setting is another scope, so it never reuses an answer; the use cases also forget a removed
    manifest's answers and a library's when its settings change, and the nightly upkeep prunes
    them by age. Only a question asked again hits (``CachedQuestion.similarity``): the same
    guards (numbers, versions, negations) and the same content terms in the same order, any
    inflection; with an embedding model, the cosine of the two questions' embeddings must also
    clear ``threshold``, as a confirmation, never as a bridge across different terms. The most
    similar at or above ``threshold`` whose picks the version still holds is the hit; its
    picks are checked again against the manifest and the filter before they are shown.

    A cache that fails is a miss (logged by class only); a question embedding that fails or
    that a budget refuses leaves the lexical similarity alone. The question is stored as
    HMACs under ``key`` and, with an embedding model, its embedding; never its text.
    """

    cache: AgentAnswerCache
    """The stored answers."""
    key: bytes
    """The instance's key for the HMACs of the questions (from its secret key)."""
    clock: Clock
    """Stamps the answers; the TTL counts from it."""
    runs: EmbeddingRuns | None = None
    """The instance's embedding model, which embeds the question; ``None``: lexical only."""
    threshold: float | None = None
    """How similar (0 to 1) a question must be to a cached one to reuse its answer; ``None``:
    ``DEFAULT_AGENT_CACHE_THRESHOLD`` with an embedding model, else
    ``DEFAULT_BM25_CACHE_THRESHOLD``."""
    audience: AgentCacheAudience = "library"
    """Who shares answers: ``library`` (every caller of the version) or ``caller``."""
    timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds to wait for the question's embedding before comparing words only."""

    async def similarity_space(self) -> str:
        """Name the space questions are compared in now.

        Returns:
            The embedding model's identity, or ``bm25`` without one.
        """
        configured = await self._configured()
        return BM25_SIMILARITY if configured is None else configured.target.identity

    async def _configured(self) -> ConfiguredEmbedding | None:
        """Resolve the embedding role, if questions are compared with it.

        Returns:
            The role, or ``None``.
        """
        return None if self.runs is None else await self.runs.configured()

    async def lookup(
        self,
        version: SearchableVersion,
        query: str,
        tag_filter: TagFilter,
        limit: int,
        *,
        model: ModelRef,
        bounds: AgentBounds,
        caller: str | None,
        own: Sequence[BudgetLimit] = (),
        repo_guidance: str = "off",
        held: Callable[[Sequence[CachedPick]], Awaitable[Sequence[ChunkId]]],
    ) -> AgentCacheLookup:
        """Find the most similar cached question of the search's scope, if similar enough.

        The scope is read first, then its answers are compared by words: only the same question
        re-asked (the same guards and content terms) can hit. With no such answer nothing is
        embedded (``store`` embeds the question if the agent answers). With one and an embedding
        model, the question is embedded to confirm it: its cosine with the cached question must
        clear the threshold too. The embedding is made after the budgets it counts to are
        checked (the instance's, the library's and the caller's, the same ones the LLM step is
        checked against); when it fails or a budget refuses it, the words decide.

        Args:
            version: The version searched.
            query: The query text.
            tag_filter: The search's tag filter.
            limit: How many chunks the pipeline is asked for: an answer asked for fewer is
                not reused.
            model: The ``llm`` role's model.
            bounds: The agent's limits.
            caller: The account searching (a paid question embedding counts to it).
            own: The library's own budgets, as the search read them.
            repo_guidance: The library's repo guidance (part of the scope).
            held: Says which of an answer's picks the pinned version holds under the filter.

        Returns:
            The lookup: the hit, if any, and what a miss is stored under.
        """
        configured = await self._configured()
        threshold = self._threshold(configured)
        scope = AgentCacheScope.of(
            version=version,
            model=model,
            tag_filter=tag_filter,
            bounds=bounds,
            similarity=BM25_SIMILARITY if configured is None else configured.target.identity,
            audience=self._audience(caller),
            repo_guidance=repo_guidance,
        )
        question = CachedQuestion.of(query, key=self.key)
        miss = AgentCacheLookup(
            scope=scope, question=question, query=query, caller=caller, own=tuple(own)
        )
        try:
            entries = await self._cache_call(self.cache.scoped(scope))
        except AgentCacheError:  # never a failed search: the agent answers
            return miss
        # Only the same question re-asked can hit (``CachedQuestion.similarity``): words find
        # the candidates, and an embedding, when there is one, only confirms them.
        candidates = [
            e for e in entries if e.limit >= limit and question.similarity(e.question) >= threshold
        ]
        if not candidates:
            return miss  # nothing could serve: nothing is embedded
        if configured is not None:
            vector = await self._embedded(version, query, configured, caller, own)
            miss = replace(miss, embedded=True)
            if vector is not None:  # else the words decide (a failure or a budget)
                question = replace(question, vector=vector)
                miss = replace(miss, question=question)
        found = await self._best(question, candidates, threshold, held)
        if found is None:
            return miss
        return replace(miss, hit=found[1], similarity=found[0])

    def _threshold(self, configured: ConfiguredEmbedding | None) -> float:
        """Say how similar a question must be in this space.

        Args:
            configured: The embedding role, if any.

        Returns:
            The operator's threshold, else the default of the space.
        """
        if self.threshold is not None:
            return self.threshold
        return DEFAULT_BM25_CACHE_THRESHOLD if configured is None else DEFAULT_AGENT_CACHE_THRESHOLD

    def _audience(self, caller: str | None) -> str:
        """Name who shares the answers of a search: everyone, or the caller alone.

        Args:
            caller: The account searching; ``None`` for a stdio MCP process.

        Returns:
            Empty with ``scope = "library"``; with ``"caller"``, an HMAC of the caller (never
            the account name itself).
        """
        return caller_audience(caller, key=self.key) if self.audience == "caller" else ""

    @staticmethod
    async def _best(
        question: CachedQuestion,
        entries: Sequence[CachedAgentAnswer],
        threshold: float,
        held: Callable[[Sequence[CachedPick]], Awaitable[Sequence[ChunkId]]],
    ) -> tuple[float, CachedAgentAnswer] | None:
        """Find the most similar answer at or above the threshold whose picks are still there.

        Args:
            question: The search's question.
            entries: The answers that could serve.
            threshold: How similar it must be.
            held: Says which of an answer's picks the pinned version holds under the filter.

        Returns:
            Its similarity and the answer, or ``None``.
        """
        ranked = sorted(
            ((question.similarity(e.question), e) for e in entries),
            key=lambda pair: -pair[0],  # stable: the newest of equally similar ones first
        )
        for score, entry in ranked:
            if score < threshold:
                break
            if await held(entry.picks):
                return score, entry
        return None

    async def _embedded(
        self,
        version: SearchableVersion,
        query: str,
        configured: ConfiguredEmbedding,
        caller: str | None,
        own: Sequence[BudgetLimit] = (),
    ) -> tuple[float, ...] | None:
        """Embed the question with the instance's embedding model, as a query.

        A paid model is checked against the budgets first (the embedding budget, and the
        instance's, the library's and the caller's, as the LLM step is) and its use recorded,
        as a hybrid search's query embedding is.

        Args:
            version: The version searched (its library's budgets apply).
            query: The query text.
            configured: The embedding role.
            caller: The account searching.
            own: The library's own budgets.

        Returns:
            The embedding, or ``None`` when a budget refuses it, the model fails or it does not
            answer within ``timeout`` (only the error's class is logged).
        """
        if self.runs is None:
            return None
        who = AiCaller(library=version.library.casefold(), user=caller)
        scopes = tuple(dict.fromkeys([*who.embedding_scopes(), *who.scopes()]))
        spend = self.runs.spend
        paid = configured.target.profile_kind not in FREE_PROFILE_KINDS
        if spend is not None and paid and await spend.reached(scopes, own) is not None:
            return None
        try:
            async with asyncio.timeout(self.timeout):
                embedded = await self._embed(query, configured)
        except EmbeddingFailedError, ProviderUnsupportedError, TimeoutError:
            return None  # never a failed search: words only
        if spend is not None:
            await spend.record(
                scopes,
                ref=configured.ref,
                profile_kind=configured.target.profile_kind,
                input_tokens=embedded.input_tokens,
                requests=embedded.requests,
            )
        return embedded.vectors[0] if len(embedded.vectors) == 1 else None

    async def store(
        self,
        version: SearchableVersion,
        lookup: AgentCacheLookup,
        picks: Sequence[CachedPick],
        *,
        limit: int,
        candidates: int,
        complete: bool,
    ) -> None:
        """Keep an agent's answer for similar questions; a cache that fails keeps nothing.

        A question the lookup did not embed (its scope held nothing to compare with) is
        embedded now, so later questions can be compared with it by meaning.

        Args:
            version: The version searched (its library's budgets apply to the embedding).
            lookup: The search's lookup (its scope and question).
            picks: The picks the pinned version held, best first.
            limit: How many chunks the agent was asked for.
            candidates: How many chunks it looked at.
            complete: False when it picked more than ``limit``.
        """
        question = lookup.question
        configured = await self._configured()
        if (
            not lookup.embedded
            and configured is not None
            and configured.target.identity == lookup.scope.similarity
        ):
            vector = await self._embedded(
                version, lookup.query, configured, lookup.caller, lookup.own
            )
            question = replace(question, vector=vector)
        answer = CachedAgentAnswer(
            scope=lookup.scope,
            question=question,
            picks=tuple(picks),
            limit=limit,
            candidates=candidates,
            complete=complete,
            created_at=self.clock.now(),
        )
        with suppress(AgentCacheError):  # costs an agent run next time only
            await self._cache_call(self.cache.put(answer))

    async def _cache_call[T](self, call: Awaitable[T]) -> T:
        """Await a call to the cache, turning any failure into ``AgentCacheError``.

        Args:
            call: The call.

        Returns:
            Its result.

        Raises:
            AgentCacheError: The call failed; only the error's class is logged, never its
                message, which may hold stored text.
        """
        try:
            return await call
        except Exception as error:
            logger.warning("the agentic answer cache failed: %s", type(error).__name__)
            raise AgentCacheError(type(error).__name__) from error

    async def _embed(self, query: str, configured: ConfiguredEmbedding) -> EmbeddedTexts:
        """Build the embedding model and embed the question.

        Args:
            query: The query text.
            configured: The embedding role.

        Returns:
            The question's vector and usage.

        Raises:
            EmbeddingFailedError: The model failed, or anything else went wrong building or
                calling it; only the error's type is logged, never its message, which may echo
                a request, a key or the query. ``CancelledError`` is no ``Exception``, so
                cancelling a search still propagates.
            ProviderUnsupportedError: This process cannot call the model.
        """
        if self.runs is None:
            raise ProviderUnsupportedError(configured.ref.profile, "this process embeds nothing")
        try:
            model = await self.runs.model(configured)
            return await model.embed_query(query)
        except EmbeddingFailedError, ProviderUnsupportedError:
            raise
        except Exception as error:
            logger.warning(
                "the agentic answer cache compares words only: the question embedding raised %s",
                type(error).__name__,
            )
            raise EmbeddingFailedError(str(configured.ref), type(error).__name__) from error


@dataclass(frozen=True, slots=True, kw_only=True)
class AgenticPipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``agentic`` (RET-04).

    An LLM (the library's ``llm`` role) browses the version in Code Mode with the read tools of
    a ``VersionBrowser``, bound to what the caller may see (the pinned version and the search's
    tag filter) and handed to the agent as its ``deps``, and answers with chunk IDs and a
    justification each. The explorer's output guardrail drops any pick ``admit`` refuses; every
    pick is then looked up again in the pinned manifest, under the tag filter: an ID of another
    version, or one the model made up, is dropped, so every result belongs to the version
    searched whatever the model or the adapter do. A run that passes a limit (``bounds``: tool
    calls, requests, tokens, the sandbox, its time), repeats a call as a loop does, passes a
    spend budget, or fails, raises ``AgentStoppedError``: ``RetrievalModes.run`` then answers
    with the best mode without an LLM step and the reason. Failures are logged by class only.
    Each read is recorded in ``reads``, the run's trace.
    """

    providers: AiProviders
    """Resolves and builds the library's ``llm`` model, and prices it."""
    chunks: ChunkRepository
    """The version's chunks."""
    search: SearchIndex
    """The version's BM25 index, the agent's ``search_docs``."""
    spend: AiSpend
    """The ledger, the budgets and the price book the run's ``SpendLimits`` use."""
    explorer: Explorer
    """Runs the agent."""
    articles: VersionArticles | None = None
    """The version's articles (``list_articles``, ``read_article``)."""
    bounds: AgentBounds = field(default_factory=AgentBounds)
    """The run's limits."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the run (``<search>.agent``), without the query text."""
    reads: AgentReads = field(default_factory=UnrecordedAgentReads)
    """The runs' trace: every read the agent made."""
    instructions: InstructionFiles | None = None
    """The instruction files kept with each manifest (repo guidance, RET-08); without it none."""
    cache: AgentAnswerCaching | None = None
    """Answers similar questions from earlier answers (#100); ``None``: every search runs the
    agent."""

    async def cached_answer(
        self,
        version: SearchableVersion,
        query: str,
        tag_filter: TagFilter,
        limit: int,
        *,
        caller: str | None,
        ai: LibraryAi | None = None,
    ) -> AgentCacheLookup | None:
        """Look a search up in the agentic answer cache (no LLM call).

        A hit is the most similar cached question of the search's scope at or above the
        threshold whose answer holds at least ``limit`` picks' worth (it was asked for as many)
        and of whose picks the pinned version, under the tag filter, still holds one.

        Args:
            version: The version searched.
            query: The query text.
            tag_filter: The search's tag filter.
            limit: How many chunks the pipeline is asked for.
            caller: The account searching (a paid question embedding counts to it).
            ai: The library's overrides as the search read them; ``None``: read them.

        Returns:
            The lookup (a hit, or a miss to store the agent's answer under); ``None`` without a
            cache, with AI off for the library or without an ``llm`` role.
        """
        if self.cache is None:
            return None
        ai = ai or await self.providers.library_modes.ai_of(version.library)
        if not ai.enabled:
            return None  # nothing of the library is sent, its question embedding included
        found = await self.providers.profile_for(ModelRole.LLM, version.library, ai)
        if found is None:
            return None
        return await self.cache.lookup(
            version,
            query,
            tag_filter,
            limit,
            model=found[0],
            bounds=self.bounds,
            caller=caller,
            own=ai.budgets,
            repo_guidance=ai.repo_guidance.value,
            held=lambda picks: self._held(version, tag_filter, picks),
        )

    async def _held(
        self, version: SearchableVersion, tag_filter: TagFilter, picks: Sequence[CachedPick]
    ) -> list[ChunkId]:
        """Say which picks the pinned version holds and the tag filter keeps.

        Args:
            version: The version searched.
            tag_filter: The search's tag filter.
            picks: A cached answer's picks.

        Returns:
            Their chunk IDs that are still there, in order.
        """
        wanted = list(dict.fromkeys(p.chunk_id for p in picks))
        stored = await self.chunks.get_many(version.manifest_id, wanted) if wanted else {}
        return [c for c in wanted if c in stored and tag_filter.keeps(stored[c].row.tags)]

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Let the agent explore the version, then keep its picks that belong to it.

        A search the agentic answer cache answers (``request.agent_cache.hit``) runs no agent:
        its cached picks are looked up again in the pinned manifest, under the tag filter, as
        the agent's own are. A fresh answer is stored for similar questions.

        Args:
            request: What to search; ``limit`` is how many chunks the agent may pick.

        Returns:
            The ``agentic`` answer: the picks found in the version, in the agent's order. A run
            that ends without an answer raises ``AgentStoppedError`` (from ``_explore``).
        """
        lookup = request.agent_cache
        if lookup is not None and lookup.hit is not None:
            answer = await self._answer(
                request, lookup.hit.picks, candidates=lookup.hit.candidates, cache_hit=True
            )
            if answer.hits:
                self.tracer.cache_hit(cache=AGENTIC_ANSWER_CACHE, mode=RetrievalMode.AGENTIC.value)
                return answer
            # Every pick went since the lookup (a re-sync or a retag): the agent answers. Its
            # spend budgets still apply inside the run (SpendLimits); only the LLM search rate
            # limit did not count it.
        library = request.version.library
        browser = VersionBrowser(
            version=request.version,
            chunks=self.chunks,
            search=self.search,
            articles=self.articles,
            tag_filter=request.tag_filter,
            reads=self.reads,
            searched_by=request.search,
        )
        with self.tracer.span(f"{request.search}.{AGENT_STAGE}", mode=RetrievalMode.AGENTIC.value):
            picks = await self._explore(request, browser, library)
        explained = await self._explained(request, browser, picks)
        answer = await self._answer(request, explained, candidates=len(browser.seen))
        if lookup is not None and self.cache is not None and answer.hits:
            kept = {h.chunk_id for h in answer.hits}
            await self.cache.store(
                request.version,
                lookup,
                [p for p in explained if p.chunk_id in kept],
                limit=request.limit,
                candidates=answer.candidates,
                complete=answer.complete,
            )
        return answer

    async def _explore(
        self, request: PipelineRequest, browser: VersionBrowser, library: str
    ) -> Sequence[AgentPick]:
        """Build the model and run the agent within ``bounds.timeout``.

        Args:
            request: The search.
            browser: The read tools on the version.
            library: The library searched.

        Returns:
            The agent's picks.

        Raises:
            AgentStoppedError: The run ended without an answer.
        """
        ai = request.library_ai or await self.providers.library_modes.ai_of(library)
        found = await self.providers.profile_for(ModelRole.LLM, library, ai)
        if found is None:
            raise AgentStoppedError(FallbackReason.MODE_UNAVAILABLE.value, "no llm role")
        ref, profile = found
        run = AgentRun(
            question=request.query,
            limit=request.limit,
            bounds=self.bounds,
            budgets=self.spend.budgets_for(ai),
            caller=AiCaller(library=library.casefold(), user=request.caller),
            price=self.spend.prices.price(ref, profile.kind.value),
        )
        try:
            async with asyncio.timeout(self.bounds.timeout):
                run = replace(run, guidance=await self._guidance(request.version, ai))
                model = await self._model(library)
                return await self.explorer.explore(
                    model, browser, run, ledger=self.spend.ledger, clock=self.spend.clock
                )
        except AgentStoppedError as stopped:
            logger.warning(
                "the agentic search of %s stopped: %s (%s)", library, stopped.reason, stopped.detail
            )
            raise
        except TimeoutError as error:
            logger.warning("the agentic search of %s ran past its time limit", library)
            reason = FallbackReason.AGENT_LIMIT_REACHED.value
            raise AgentStoppedError(reason, "timeout") from error
        except Exception as error:  # an agentic search never fails a search (RET-04)
            # The class only: the message may echo a request, a key or the query.
            kind_of = type(error).__name__
            logger.warning("the agentic search of %s failed: %s", library, kind_of)
            raise AgentStoppedError(FallbackReason.AGENT_FAILED.value, kind_of) from error

    async def _guidance(self, version: SearchableVersion, ai: LibraryAi) -> GuidanceFiles | None:
        """Read the searched version's instruction files, when the library's repo guidance is on.

        Only the files kept with the version's own manifest, framed and bounded
        (``GuidanceFiles.of``). A read that fails ends the run like any other failure
        (``agent_failed``, logged by class only); their text is never logged.

        Args:
            version: The exact version searched.
            ai: The library's AI settings.

        Returns:
            The files for the run, or ``None``.
        """
        if ai.repo_guidance is RepoGuidance.OFF or self.instructions is None:
            return None
        files = await self.instructions.of(version.manifest_id)
        return GuidanceFiles.of(files, trusted=ai.repo_guidance is RepoGuidance.TRUSTED)

    async def _model(self, library: str) -> object:
        """Build the library's ``llm`` model from the profile as it is now.

        Args:
            library: The library searched.

        Returns:
            The model handle.

        Raises:
            AgentStoppedError: The role or its profile went away since the mode was chosen.
        """
        model = await self.providers.model_for(ModelRole.LLM, library)
        if model is None:
            raise AgentStoppedError(FallbackReason.MODE_UNAVAILABLE.value, "no llm role")
        return model

    async def _explained(
        self, request: PipelineRequest, browser: VersionBrowser, picks: Sequence[AgentPick]
    ) -> list[CachedPick]:
        """Give each picked chunk its justification and how the agent reached it.

        Args:
            request: The search.
            browser: The read tools, which recorded the explored path.
            picks: The agent's picks, best first.

        Returns:
            One pick per chunk, in order: its first justification, made safe to show, and the
            calls up to the first that reached its article (every call for a chunk the pinned
            version does not hold, which is dropped later).
        """
        first: dict[ChunkId, str] = {}
        for pick in picks:
            first.setdefault(ChunkId(pick.chunk_id), pick.justification)
        rows = await self.chunks.get_many(request.version.manifest_id, list(first)) if first else {}
        return [
            CachedPick(
                chunk_id=chunk_id,
                justification=model_text(why, MAX_JUSTIFICATION_CHARS),
                explored_path=browser.path_to(rows[chunk_id].row.article_path)
                if chunk_id in rows
                else (),
            )
            for chunk_id, why in first.items()
        ]

    async def _answer(
        self,
        request: PipelineRequest,
        picks: Sequence[CachedPick],
        *,
        candidates: int,
        cache_hit: bool = False,
    ) -> PipelineAnswer:
        """Keep the picks the pinned version holds and the tag filter allows, as hits.

        Args:
            request: The search.
            picks: The agent's picks (or a cached answer's), best first, once each.
            candidates: How many chunks the agent looked at.
            cache_hit: The picks come from the agentic answer cache.

        Returns:
            The ``agentic`` answer; each hit carries its justification and explored path.
        """
        wanted = [p.chunk_id for p in picks]
        why = {p.chunk_id: p for p in picks}
        stored = await self.chunks.get_many(request.version.manifest_id, wanted)
        kept = [
            stored[c]
            for c in wanted
            if c in stored and request.tag_filter.keeps(stored[c].row.tags)
        ]
        terms = search_terms(request.query)
        hits = []
        for rank, chunk in enumerate(kept[: request.limit]):
            hit = leading_hit(chunk.row.chunk_id, 1.0 / (rank + 1), chunk.chunk.content, terms)
            pick = why[chunk.row.chunk_id]
            hits.append(
                replace(hit, justification=pick.justification, explored_path=pick.explored_path)
            )
        return PipelineAnswer(
            mode=RetrievalMode.AGENTIC,
            hits=tuple(hits),
            candidates=max(candidates, len(kept)),
            reranked=0,
            complete=len(kept) <= request.limit,
            cache_hit=cache_hit,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class HydePipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``hybrid_hyde`` (RET-03).

    The ``llm`` role writes a short hypothetical answer to the query (HyDE, Gao et al. 2022); its
    embedding, closer to the docs' wording than the question's, searches the vector half, while
    BM25 keeps the query itself (``HybridPipeline.fuse``). The answer is cached per normalized
    query (an HMAC under ``cache_key``), manifest and model, so a repeated query of the same
    version calls no LLM; a cache hit is no LLM call, so ``RetrievalModes.within_budget`` lets it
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
