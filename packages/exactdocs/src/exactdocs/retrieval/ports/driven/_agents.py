"""The agents retrieval runs: the agentic explorer and the answering agent.

With the explorer's trace of reads and the answer's progress callback.
"""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.retrieval.models import AgentPick, AgentRead, AgentRun, AnswerDraft
from exactdocs.retrieval.ports.driven._browsing import DocsBrowser, LibrariesBrowser
from exactdocs.retrieval.ports.driven._spending import SpendLedger
from exactdocs_kernel import Clock


class AgentReads(Protocol):
    """The agentic explorer's trace: every read it made, where it was bound and what it served.

    The eval suite records them to check that every agentic run stayed within the version the
    question asked for (docs/evals/suite.md); with telemetry on, each is an event of the run's span.
    Nothing is recorded by default.
    """

    def record(self, read: AgentRead) -> None:
        """Record one read.

        Args:
            read: The read; it holds no argument and no text.
        """
        ...


class AnswerProgress(Protocol):
    """Hears how far an agentic answer has got (#428), for a progress stream."""

    def tool_call(self, made: int, limit: int) -> None:
        """Hear that the agent made another tool call.

        Args:
            made: Tool calls made so far, ``run_code`` and the reads inside it.
            limit: The most it may make (``max_tool_calls``).
        """
        ...


class Answerer(Protocol):
    """Runs the answering agent (#428): an LLM that reads several libraries and writes an answer.

    The pydantic-ai adapter runs an agent in harness Code Mode, as ``Explorer`` does, with the
    browser's read tools inside ``run_code`` only, bounded by ``run.bounds`` and the spend budgets
    (``SpendLimits`` over ``ledger``), instrumented without content, and ended on a loop. Its
    output guardrail keeps only the citations ``browser.admit`` admits. A run that stops returns a
    draft with ``stopped`` set and what it used, never raises for it.
    """

    async def answer(
        self,
        model: object,
        browser: LibrariesBrowser,
        run: AgentRun,
        *,
        ledger: SpendLedger,
        clock: Clock,
        progress: AnswerProgress | None = None,
    ) -> AnswerDraft:
        """Answer ``run.question`` from the browser's libraries.

        Args:
            model: The ``llm`` role's pydantic-ai model.
            browser: The read tools on the question's scope.
            run: The question, the limits and who pays (``run.limit``: most citations).
            ledger: The spend rows the harness ``SpendLimits`` reads and records to.
            clock: Decides the spend windows.
            progress: Hears each tool call; none by default.

        Returns:
            The answer and its citations, or why the run stopped; with its usage either way.
        """
        ...


class Explorer(Protocol):
    """Runs the agentic explorer: an LLM that browses one version and picks the chunks (RET-04).

    The pydantic-ai adapter runs an agent in harness Code Mode, with the browser's read tools
    callable only inside the Monty sandbox of ``run_code``, bounded by ``run.bounds`` and the
    spend budgets (the harness ``SpendLimits`` over ``ledger``). It is instrumented without
    content. Its output guardrail keeps only the picks ``browser.admit`` admits, and a run that
    repeats a call (tool and arguments) ``run.bounds.max_repeated_calls`` times ends as a loop.
    The caller still checks the picks against the version.
    """

    async def explore(
        self,
        model: object,
        browser: DocsBrowser,
        run: AgentRun,
        *,
        ledger: SpendLedger,
        clock: Clock,
    ) -> Sequence[AgentPick]:
        """Run the agent until it answers.

        Args:
            model: The ``llm`` role's model, as ``ModelFactory.chat_model`` built it.
            browser: The read tools, bound to the version searched (the agent's ``deps``).
            run: The question, the limits and who pays.
            ledger: Where the run's spend is recorded and budgets are read.
            clock: Decides the spend windows.

        Returns:
            The chunks it answers with, best first, at most ``run.limit``.

        Raises:
            AgentStoppedError: The run ended without an answer: a limit, a budget, a loop or a
                failure; its ``reason`` is the fallback reason to show.
        """
        ...
