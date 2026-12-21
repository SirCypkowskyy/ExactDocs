"""The answering agent's run, bounded by its time limit."""

import asyncio
import logging
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._agents import AGENT_STAGE, ANSWER_STAGE
from exactdocs.retrieval.errors import AgentStoppedError
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentRun,
    AnswerDraft,
    FallbackReason,
    ModelRef,
    ProviderProfile,
    RetrievalMode,
)
from exactdocs.retrieval.ports.driven import Answerer, AnswerProgress, SearchTracer
from exactdocs.retrieval.use_cases._answering import LibrariesScope
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._spending import AiSpend
from exactdocs.retrieval.use_cases._tracing import UntracedSearches

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentAnswerRun:
    """Runs the answering agent within ``bounds.timeout``; a run that fails or times out stops.

    ``AnswerQuestionUseCase`` builds it from its own fields. An answer never fails for its agent:
    a run that stops returns a draft with the reason, and only the error's class is logged.
    """

    providers: AiProviders
    """Resolves and builds the ``llm`` role, and each library's AI settings."""
    spend: AiSpend
    """The ledger, the budgets, the rate limit and the price book."""
    answerer: Answerer | None = None
    """Runs the agent; without it no answer can run."""
    bounds: AgentBounds = field(default_factory=AgentBounds)
    """The run's limits."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the run, without the question."""

    async def run(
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
