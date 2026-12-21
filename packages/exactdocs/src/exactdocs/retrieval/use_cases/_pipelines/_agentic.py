"""The ``agentic`` pipeline: an LLM explores the version and picks chunks."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._agents import AGENT_STAGE
from exactdocs.retrieval.constants._cache import AGENTIC_ANSWER_CACHE
from exactdocs.retrieval.errors import AgentStoppedError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentCacheLookup,
    AgentPick,
    AgentRun,
    AiCaller,
    FallbackReason,
    GuidanceFiles,
    LibraryAi,
    PipelineAnswer,
    PipelineRequest,
    RepoGuidance,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import (
    AgentReads,
    ChunkRepository,
    Explorer,
    InstructionFiles,
    SearchIndex,
    SearchTracer,
    VersionArticles,
)
from exactdocs.retrieval.use_cases._answering import VersionBrowser
from exactdocs.retrieval.use_cases._caches import AgentAnswerCaching
from exactdocs.retrieval.use_cases._pipelines._picks import (
    explained_picks,
    held_picks,
    picked_answer,
)
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs.retrieval.use_cases._tracing import UnrecordedAgentReads, UntracedSearches

logger = logging.getLogger(__name__)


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
            held=lambda picks: held_picks(self.chunks, version, tag_filter, picks),
        )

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
            answer = await picked_answer(
                self.chunks,
                request,
                lookup.hit.picks,
                candidates=lookup.hit.candidates,
                cache_hit=True,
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
        explained = await explained_picks(self.chunks, request, browser, picks)
        answer = await picked_answer(self.chunks, request, explained, candidates=len(browser.seen))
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
