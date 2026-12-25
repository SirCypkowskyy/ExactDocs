"""The agent's ``deps``, and reads that hide a host's error."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from pydantic_ai import RunContext

from exactdocs.retrieval.constants._agents import (
    READ_FAILED,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Reads[B]:
    """The agent's ``deps``: the caller's scope (the browser) and what the run has done so far.

    The browser is bound to the caller's scope (the explorer's: the version searched and the
    search's tag filter; the answering agent's: the question's libraries); being the deps, it
    never appears in a tool's arguments, so the model cannot name another scope.
    """

    browser: B
    """The read tools, bound to the caller's scope."""
    max_repeated_calls: int
    """The same call made this many times is a loop: the run ends."""
    failures: list[str] = field(default_factory=list)
    """The class of each exception a read raised; any ends the run (``agent_failed``)."""
    calls: dict[str, int] = field(default_factory=dict)
    """How often each call (tool name and argument hash) was made."""
    loops: list[str] = field(default_factory=list)
    """The tool of each call that looped; any ends the run (``agent_loop_detected``)."""
    rejected: list[int] = field(default_factory=list)
    """How many picks of each answer the output guardrail rejected."""
    progress: Callable[[int], None] | None = None
    """Hears the number of calls made so far after each call (a progress stream)."""


class _ReadFailedError(RuntimeError):
    """What the sandbox sees when a read fails: a fixed text, never the host's error."""

    def __init__(self) -> None:
        """Say a read failed, and nothing else."""
        super().__init__(READ_FAILED)


async def attempt[T, B](
    ctx: RunContext[Reads[B]], read: Callable[[B], Awaitable[T]]
) -> tuple[T] | None:
    """Run one read on the browser; a host error is recorded by class only.

    Args:
        ctx: The run.
        read: The read, given the browser.

    Returns:
        What the read returned (in a 1-tuple), or ``None`` when it raised an ``Exception``.
    """
    # Gathered rather than caught, so an error raised after it has no chained host error
    # (a span's stack trace would quote it).
    (outcome,) = await asyncio.gather(read(ctx.deps.browser), return_exceptions=True)
    if isinstance(outcome, Exception):
        ctx.deps.failures.append(type(outcome).__name__)
        return None
    if isinstance(outcome, BaseException):  # cancellation and the like pass through
        raise outcome
    return (outcome,)


async def guarded[T, B](ctx: RunContext[Reads[B]], read: Callable[[B], Awaitable[T]]) -> T:
    """Run one read; a host error is recorded by class and replaced by a fixed one.

    The host's message (SQL, a DSN, a path) never reaches the sandbox, the model or a span;
    ``RunEnders`` ends the run once the snippet returns.

    Args:
        ctx: The run.
        read: The read, given the browser.

    Returns:
        What the read returned.

    Raises:
        _ReadFailedError: The read raised anything.
    """
    if (got := await attempt(ctx, read)) is None:
        raise _ReadFailedError
    return got[0]
