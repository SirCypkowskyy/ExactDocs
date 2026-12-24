"""The explorer agent: its model, its sandbox, its answer and its run."""

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.models.instrumented import InstrumentationSettings, InstrumentedModel
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness.code_mode import CodeMode
from pydantic_ai_harness.guardrails import GuardrailResult, OutputGuardrail

from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._reads import Reads, attempt
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._run_enders import (
    HostFailureError,
    RunEnders,
    stop_reason,
    stopping_errors,
)
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._tools import read_tools
from exactdocs.retrieval.adapters.driven.ai_guidance_sdk import (
    UsageFloor,
    guidance_capabilities,
    guidance_workspace,
)
from exactdocs.retrieval.adapters.driven.harness_spend import agent_limits
from exactdocs.retrieval.constants._agents import (
    EXPLORER_GUIDANCE,
    EXPLORER_INSTRUCTIONS,
    EXPLORER_TOOLS,
    EXPLORER_TRUSTED_GUIDANCE,
    MAX_AGENT_PICKS,
)
from exactdocs.retrieval.errors import AgentStoppedError, ProviderUnsupportedError
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentPick,
    AgentRun,
    GuidanceFiles,
)
from exactdocs.retrieval.ports.driven import DocsBrowser, SpendLedger
from exactdocs_kernel import Clock

logger = logging.getLogger(__package__)


class _Pick(BaseModel):
    """A chunk that answers the question."""

    model_config = ConfigDict(use_attribute_docstrings=True, extra="ignore")

    chunk_id: str
    """A chunk ID a read function returned."""
    justification: str
    """One sentence: why this chunk answers the question."""


class _Answer(BaseModel):
    """The chunks that answer the question, best first."""

    model_config = ConfigDict(use_attribute_docstrings=True, extra="ignore")

    picks: list[_Pick] = Field(max_length=MAX_AGENT_PICKS)
    """The chunks, best first; empty when nothing answers the question."""


async def _admitted_only(ctx: RunContext[Reads[DocsBrowser]], output: object) -> GuardrailResult:
    """The output guardrail: keep only the picks the caller may be answered with.

    Args:
        ctx: The run; its ``deps`` holds the browser, bound to the caller's scope.
        output: The agent's answer (an ``_Answer``).

    Returns:
        ``allow`` when every pick is admitted; else ``replace`` with the admitted ones only;
        ``block`` for anything but an answer (the run then fails: ``agent_failed``).

    Raises:
        HostFailureError: The check failed on the host.
    """
    if not isinstance(output, _Answer):
        return GuardrailResult.block()
    picks = output.picks
    got = await attempt(ctx, lambda browser: browser.admit([p.chunk_id for p in picks]))
    if got is None:
        raise HostFailureError
    admitted = set(got[0])
    kept = [p for p in picks if p.chunk_id in admitted]
    if len(kept) == len(picks):
        return GuardrailResult.allow()
    ctx.deps.rejected.append(len(picks) - len(kept))
    return GuardrailResult.replace(_Answer(picks=kept))


def instrumented(model: object) -> InstrumentedModel:
    """Narrow the factory's handle to a pydantic-ai model instrumented without content.

    Args:
        model: What ``ModelFactory.chat_model`` returned.

    Returns:
        The model: the factory's when it records no content, else instrumented here with
        ``include_content=False`` (the agent run then records its own and its tools' spans too).

    Raises:
        ProviderUnsupportedError: The handle is not a pydantic-ai model.
    """
    if not isinstance(model, Model):
        role, reason = "llm", "it built no chat model"
        raise ProviderUnsupportedError(role, reason)
    if isinstance(model, InstrumentedModel):
        if not model.instrumentation_settings.include_content:
            return model
        model = model.wrapped
    return InstrumentedModel(model, InstrumentationSettings(include_content=False))


def _guidance_words(guidance: GuidanceFiles | None) -> str:
    """Say in the instructions how to take the repository's notes.

    Args:
        guidance: The run's files, if any.

    Returns:
        Nothing without guidance; the untrusted-note wording, and for a trusted library also
        the wording that introduces its root file.
    """
    if guidance is None:
        return ""
    return EXPLORER_GUIDANCE + (EXPLORER_TRUSTED_GUIDANCE if guidance.trusted else "")


def code_mode[B](bounds: AgentBounds, tools: Sequence[str]) -> CodeMode[Reads[B]]:
    """Put the read tools behind ``run_code``, within Monty's resource limits.

    Args:
        bounds: The run's limits.
        tools: The names of the read tools.

    Returns:
        The capability.
    """
    return CodeMode(
        tools=list(tools),
        max_tool_calls=bounds.max_tool_calls,
        resource_limits={
            "max_duration_seconds": bounds.sandbox_seconds,
            "max_memory": bounds.sandbox_memory,
            "max_suspensions": bounds.sandbox_suspensions,
        },
    )


async def explore(
    model: object,
    browser: DocsBrowser,
    run: AgentRun,
    *,
    ledger: SpendLedger,
    clock: Clock,
) -> list[AgentPick]:
    """Run the explorer agent on the question and return its picks.

    Args:
        model: The ``llm`` role's pydantic-ai model.
        browser: The read tools on the version searched (the agent's ``deps``).
        run: The question, the limits and who pays.
        ledger: The spend rows the harness ``SpendLimits`` reads and records to.
        clock: Decides the spend windows.

    Returns:
        At most ``run.limit`` picks, best first, as the model wrote them, less those the output
        guardrail rejected.

    Raises:
        AgentStoppedError: A budget (``llm_budget_reached``), a limit (``agent_limit_reached``),
            a loop (``agent_loop_detected``) or a failure (``agent_failed``) ended the run.
    """
    limits = agent_limits(
        ledger=ledger, budgets=run.budgets, caller=run.caller, clock=clock.now, price=run.price
    )
    bounds = run.bounds
    usage = UsageLimits(
        request_limit=bounds.max_requests,
        total_tokens_limit=bounds.max_tokens,
        tool_calls_limit=bounds.max_tool_calls,
    )
    guidance = run.guidance
    chat = instrumented(model)
    if guidance:  # it streams: a stream that reports no usage is counted by its characters
        chat = InstrumentedModel(UsageFloor(chat.wrapped), chat.instrumentation_settings)
    agent = Agent(
        chat,
        name="exactdocs-explorer",
        deps_type=Reads[DocsBrowser],
        output_type=_Answer,
        instructions=EXPLORER_INSTRUCTIONS + _guidance_words(guidance),
        tools=read_tools(),
        capabilities=[
            code_mode(bounds, EXPLORER_TOOLS),
            limits.spend,
            RunEnders[DocsBrowser](),
            *(guidance_capabilities(guidance) if guidance else ()),
            OutputGuardrail[Reads[DocsBrowser]](guard=_admitted_only),
        ],
    )
    reads = Reads[DocsBrowser](browser=browser, max_repeated_calls=bounds.max_repeated_calls)
    # Repo guidance (RET-08): only this version's files, in a read-only workspace of their own.
    workspace = guidance_workspace(guidance) if guidance else None
    try:
        result = await agent.run(run.question, deps=reads, usage_limits=usage, workspace=workspace)
    except stopping_errors() as error:
        reason, detail = stop_reason(error, reads)
        raise AgentStoppedError(reason.value, detail) from error
    if reads.rejected:  # the count only: a chunk ID or a path is not logged
        logger.warning(
            "the output guardrail rejected %d pick(s) outside the version searched or the "
            "caller's tags",
            sum(reads.rejected),
        )
    picks = result.output.picks[: run.limit]
    return [AgentPick(chunk_id=p.chunk_id, justification=p.justification) for p in picks]
