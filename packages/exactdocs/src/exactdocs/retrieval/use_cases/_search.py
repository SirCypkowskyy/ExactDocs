"""Search and the remaining retrieval use cases.

The modes still live here, with the search across libraries and the answers that build on
them.
"""

import asyncio
import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants import (
    AGENT_STAGE,
    ANSWER_STAGE,
    CHARS_PER_TOKEN,
    FREE_PROFILE_KINDS,
    MAX_ANSWER_CHARS,
    MAX_ANSWER_LIBRARIES,
    MAX_JUSTIFICATION_CHARS,
    MAX_QUOTE_CHARS,
    MAX_SEARCHED_LIBRARIES,
    PATH_PREFIX_POOL,
    PHRASE_POOL,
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
    RetrievalOut,
    SearchAllQuery,
    SearchAllResult,
)
from exactdocs.retrieval.errors import (
    AgentStoppedError,
    InvalidVectorError,
    ModeNotAllowedError,
    RetiredEmbeddingSpaceError,
    UnavailableModeError,
    UnknownEmbeddingSpaceError,
    VectorDimensionError,
    VectorStoreUnavailableError,
    VersionNotIndexedError,
)
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentCacheLookup,
    AgentRun,
    AiCaller,
    AnswerCitation,
    AnswerDraft,
    AnswerUsage,
    BudgetLimit,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    FallbackReason,
    LibraryAi,
    ManifestHit,
    ModeChoice,
    ModelRef,
    ModelRole,
    ModeRegistry,
    ModeSource,
    PipelineAnswer,
    PipelineRequest,
    ProviderProfile,
    QuotedPhrases,
    RerankLimits,
    RerankWith,
    ResultGrouping,
    RetrievalMode,
    SearchableVersion,
    SearchHit,
    SpendWindow,
    StoredChunk,
    TagFilter,
    VectorHit,
    convex_fusion_across_manifests,
    search_terms,
    source_link,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    AgentReads,
    Answerer,
    AnswerProgress,
    ChunkRepository,
    DefaultVersions,
    LibraryModes,
    ModelRoles,
    RetrievalPipeline,
    SearchableVersions,
    SearchIndex,
    SearchTracer,
    VectorIndex,
    VersionArticles,
)
from exactdocs.retrieval.use_cases._agentic import model_markdown, model_text
from exactdocs.retrieval.use_cases._answering import LibrariesScope, VersionBrowser
from exactdocs.retrieval.use_cases._embedding import EmbeddingRuns
from exactdocs.retrieval.use_cases._modes import ModePolicy, pick_reranker
from exactdocs.retrieval.use_cases._pipelines import AgenticPipeline, HybridPipeline, HydePipeline
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._reranking import Reranking, fallen_back
from exactdocs.retrieval.use_cases._results import chunks_of, grouped, leading_hit
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs.retrieval.use_cases._tracing import UnrecordedAgentReads, UntracedSearches
from exactdocs_kernel import inside

logger = logging.getLogger(__package__)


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
        vector = await hybrid.vector_half.query_vector(
            space, text, mode=mode, scopes=scopes, search=SEARCH_ALL
        )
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
