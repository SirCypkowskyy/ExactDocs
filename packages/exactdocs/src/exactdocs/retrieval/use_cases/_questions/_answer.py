"""Answering a question from chosen libraries with an agent (#428)."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._agents import (
    ANSWER_STAGE,
    MAX_ANSWER_CHARS,
    MAX_ANSWER_LIBRARIES,
)
from exactdocs.retrieval.constants._spending import SPEND_SCOPE_LIBRARY, TOKENS_PER_MILLION
from exactdocs.retrieval.dtos import AnswerLibraryOut, AnswerQuery, AnswerResult, AnswerUsageOut
from exactdocs.retrieval.errors import ModeNotAllowedError, UnavailableModeError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentRun,
    AiCaller,
    AnswerUsage,
    BudgetLimit,
    FallbackReason,
    ModelRef,
    ProviderProfile,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    AgentReads,
    Answerer,
    AnswerProgress,
    ChunkRepository,
    DefaultVersions,
    SearchableVersions,
    SearchIndex,
    SearchTracer,
    VersionArticles,
)
from exactdocs.retrieval.use_cases._access import default_versions
from exactdocs.retrieval.use_cases._agentic import model_markdown
from exactdocs.retrieval.use_cases._answering import LibrariesScope, VersionBrowser
from exactdocs.retrieval.use_cases._modes import ModePolicy
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._questions._agent_run import AgentAnswerRun
from exactdocs.retrieval.use_cases._questions._checks import may_use_agent, tightest
from exactdocs.retrieval.use_cases._questions._sources import cited_sources
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs.retrieval.use_cases._tracing import UnrecordedAgentReads, UntracedSearches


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

    @property
    def _agent(self) -> AgentAnswerRun:
        """Runs the agent within its limits.

        Returns:
            The run over this use case's providers, spend, answerer, limits and tracer.
        """
        return AgentAnswerRun(
            providers=self.providers,
            spend=self.spend,
            answerer=self.answerer,
            bounds=self.bounds,
            tracer=self.tracer,
        )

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
        if not may_use_agent(limit):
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
        scope, _, omitted = await default_versions(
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
        draft = await self._agent.run(found, browser, run, progress)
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
                "sources": await cited_sources(
                    self.chunks, draft, browser, enabled, query.max_sources
                ),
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
        return enabled, without_ai, tightest(owns)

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
