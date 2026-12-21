"""The modes: which one a search runs, and its pipeline on one version."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._modes import SEARCH_DOCS
from exactdocs.retrieval.constants._queries import PHRASE_POOL
from exactdocs.retrieval.errors import AgentStoppedError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    FallbackReason,
    LibraryAi,
    ModeChoice,
    ModeRegistry,
    PipelineAnswer,
    PipelineRequest,
    QuotedPhrases,
    RerankLimits,
    RerankWith,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import (
    ChunkRepository,
    LibraryModes,
    ModelRoles,
    RetrievalPipeline,
    VectorIndex,
)
from exactdocs.retrieval.use_cases._embedding import EmbeddingRuns
from exactdocs.retrieval.use_cases._modes._budgets import ModeBudgets
from exactdocs.retrieval.use_cases._modes._phrases import holding_phrases
from exactdocs.retrieval.use_cases._modes._policy import ModePolicy
from exactdocs.retrieval.use_cases._modes._reranker import pick_reranker
from exactdocs.retrieval.use_cases._modes._reranks import ModeReranking
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._reranking import Reranking
from exactdocs.retrieval.use_cases._spending import AiSpend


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

    @property
    def budgets(self) -> ModeBudgets:
        """Skips the LLM step or the paid rerank a budget or the rate limit refuses.

        Returns:
            The checks over this build's pipelines, spend and reranking.
        """
        return ModeBudgets(pipelines=self.pipelines, spend=self.spend, reranking=self.reranking)

    @property
    def reranks(self) -> ModeReranking:
        """Reranks an answer as the search's choice says, and records the spend.

        Returns:
            The reranking over this build's reranker and spend.
        """
        return ModeReranking(reranking=self.reranking, spend=self.spend)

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
        ``limit``: the caller reranks them (``ModeReranking.rerank``), then keeps ``limit``
        (``cut``).

        Args:
            choice: The mode picked by ``choose``.
            version: The exact version searched.
            query: The query text.
            tag_filter: Which chunks may be returned.
            limit: How many hits the caller shows at most.
            search: The search it runs in, which names the spans of the pipeline's stages.

        Returns:
            The pipeline's answer; the choice's fallback reason unless the pipeline gave one
            (``ModeBudgets.within_budget`` sets ``llm_budget_reached`` or ``llm_rate_limited`` on
            it when a limit skipped the LLM step or the rerank). A mode that searches vectors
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
            answer = await holding_phrases(self.chunks, version, answer, phrases, depth)
        if answer.fallback_reason is None and choice.fallback_reason is not None:
            return replace(answer, fallback_reason=choice.fallback_reason)
        return answer
