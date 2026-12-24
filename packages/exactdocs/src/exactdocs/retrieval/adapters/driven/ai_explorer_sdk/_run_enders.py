"""What ends a run early: a loop, a tripped sandbox limit, a failed read or a budget."""

import hashlib
import json
from typing import Any

import pydantic_monty
from pydantic_ai import RunContext
from pydantic_ai.capabilities import (
    AbstractCapability,
    ValidatedToolArgs,
    WrapToolExecuteHandler,
)
from pydantic_ai.exceptions import (
    AgentRunError,
    ToolRetryError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.spend_limits import SpendLimitExceeded

from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._reads import Reads
from exactdocs.retrieval.constants._agents import (
    REPEATED_CALL,
    RUN_CODE,
    SANDBOX_LIMIT_MARKERS,
)
from exactdocs.retrieval.models import (
    FallbackReason,
)


class _RepeatedCallError(RuntimeError):
    """What the sandbox sees for a read call that loops, and for every read after it."""

    def __init__(self) -> None:
        """Say the call repeated, and nothing else."""
        super().__init__(REPEATED_CALL)


class HostFailureError(Exception):
    """A read failed on the host (the database, the catalog): the run ends."""


class _LoopDetectedError(Exception):
    """The agent made the same call ``max_repeated_calls`` times: the run ends."""


class _SandboxLimitError(Exception):
    """A ``run_code`` snippet tripped one of Monty's resource limits: the run ends."""


def _tripped(error: BaseException) -> bool:
    """Say whether a failed tool call was Monty stopping a snippet at a resource limit.

    Code Mode reports it as a retry for the model (``ToolRetryError`` from a ``ModelRetry``
    raised from Monty's error); the error chain still holds Monty's error.

    Args:
        error: What the tool call raised.

    Returns:
        True for a time, memory or host-interaction limit, or a sandbox worker that crashed.
    """
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, pydantic_monty.MontyCrashedError):
            return True
        if isinstance(seen, pydantic_monty.MontyRuntimeError):
            message = seen.display(format="msg")
            return any(marker in message for marker in SANDBOX_LIMIT_MARKERS)
        seen = seen.__cause__ or seen.__context__
    return False


def _call_key(call: ToolCallPart, args: ValidatedToolArgs) -> str:
    """Name a call by its tool and a hash of its arguments, so equal calls get equal keys.

    Args:
        call: The tool call.
        args: Its validated arguments.

    Returns:
        ``<tool>:<sha256 of the arguments as sorted JSON>``.
    """
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"), default=repr)
    return f"{call.tool_name}:{hashlib.sha256(canonical.encode()).hexdigest()}"


def _looping(ctx: RunContext[Reads[Any]], call: ToolCallPart, args: ValidatedToolArgs) -> bool:
    """Count a call; say whether the run is looping (this call or one before it repeated).

    Args:
        ctx: The run.
        call: The tool call.
        args: Its validated arguments.

    Returns:
        True once any call was made ``max_repeated_calls`` times.
    """
    key = _call_key(call, args)
    made = ctx.deps.calls[key] = ctx.deps.calls.get(key, 0) + 1
    if ctx.deps.progress is not None:
        ctx.deps.progress(sum(ctx.deps.calls.values()))
    if made >= ctx.deps.max_repeated_calls:
        ctx.deps.loops.append(call.tool_name)
    return bool(ctx.deps.loops)


class RunEnders[B](AbstractCapability[Reads[B]]):
    """Ends the run on a loop, a tripped Monty limit or a failed read, instead of a model retry.

    A loop is checked at every call: the same tool with the same arguments (by hash) for the
    ``max_repeated_calls``-th time. A ``run_code`` call that loops ends the run before it runs; a
    read call that loops, and every read after it, raises ``REPEATED_CALL`` into the sandbox, and
    the run ends when the snippet returns. Failed reads and Monty limits are checked when a
    ``run_code`` call ends; a failed read ends the run even when the snippet caught its error.
    """

    async def wrap_tool_execute(
        self,
        ctx: RunContext[Reads[B]],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> object:
        """Run the tool; for ``run_code``, end the run on a tripped limit or a failed read.

        Args:
            ctx: The run.
            call: The tool call.
            tool_def: The tool's definition.
            args: Its validated arguments.
            handler: Runs the tool.

        Returns:
            What the tool returned.

        Raises:
            _LoopDetectedError: This ``run_code`` call looped (``end_if_stopped`` ends the run
                for a failed or looping read of the snippet).
            _RepeatedCallError: This read call looped, or one before it did (to the sandbox).
            _SandboxLimitError: The snippet tripped a resource limit.
            ToolRetryError: The snippet failed otherwise: the model is asked to retry.
        """
        if tool_def.kind != "function":  # the answer (output tool) is the output guardrail's
            return await handler(args)
        if _looping(ctx, call, args):
            if call.tool_name == RUN_CODE:
                raise _LoopDetectedError
            raise _RepeatedCallError
        if call.tool_name != RUN_CODE:
            return await handler(args)
        try:
            result = await handler(args)
        except ToolRetryError as error:
            end_if_stopped(ctx)
            if _tripped(error):
                raise _SandboxLimitError from error
            raise
        end_if_stopped(ctx)
        return result


def end_if_stopped(ctx: RunContext[Reads[Any]]) -> None:
    """End the run once a ``run_code`` call is over, if a read failed or looped meanwhile.

    Args:
        ctx: The run.

    Raises:
        HostFailureError: A read of the snippet failed on the host.
        _LoopDetectedError: A read of the snippet looped.
    """
    if ctx.deps.failures:
        raise HostFailureError from None
    if ctx.deps.loops:
        raise _LoopDetectedError from None


def stopping_errors() -> tuple[type[Exception], ...]:
    """Name what ends a run without an answer (``stop_reason`` names why).

    Returns:
        The exception classes.
    """
    return (
        SpendLimitExceeded,
        UsageLimitExceeded,
        HostFailureError,
        _LoopDetectedError,
        _SandboxLimitError,
        UnexpectedModelBehavior,
        AgentRunError,
    )


def stop_reason(error: BaseException, reads: Reads[Any]) -> tuple[FallbackReason, str]:
    """Say why a run ended without an answer.

    Args:
        error: What the run raised (one of ``stopping_errors()``).
        reads: The run's state.

    Returns:
        The reason, and a detail to log (classes and tool names only, never text).
    """
    match error:
        case SpendLimitExceeded():  # a UsageLimitExceeded too: matched first
            return FallbackReason.LLM_BUDGET_REACHED, "spend limit"
        case UsageLimitExceeded():
            return FallbackReason.AGENT_LIMIT_REACHED, "usage limit"
        case HostFailureError():
            return FallbackReason.AGENT_FAILED, ",".join(dict.fromkeys(reads.failures))
        case _LoopDetectedError():
            return FallbackReason.AGENT_LOOP_DETECTED, ",".join(dict.fromkeys(reads.loops))
        case _SandboxLimitError():
            return FallbackReason.AGENT_LIMIT_REACHED, "sandbox limit"
        case _:
            return FallbackReason.AGENT_FAILED, type(error).__name__
