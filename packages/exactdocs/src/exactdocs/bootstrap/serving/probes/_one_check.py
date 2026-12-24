"""Runs one database check at a time, and waits for it no longer than a budget."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- the check in flight
class OneCheckAtATime[T]:
    """Runs a database check in a task of its own, one at a time, and waits for it a budget long.

    A check still running when the budget is up is left to finish on its own: a later call waits
    for that same check instead of starting a new one, so a stuck database never holds more
    than one connection for it. A call may therefore get the result of a check an earlier call
    started; it is fresh when it arrives. ``settle`` ends the check in flight when the app stops.
    """

    check: Callable[[], Coroutine[object, object, T]]
    """The check; it answers for every error it expects, so the task only fails on a bug."""
    budget: float
    """Seconds a call waits for the check."""
    pending: asyncio.Task[T] | None = field(default=None, init=False)
    """The check in flight, if any: the reference that keeps its task alive until it is done."""

    async def __call__(self) -> T:
        """Wait for the check in flight, or a new one, at most ``budget`` seconds.

        Returns:
            What the check found.

        Raises:
            TimeoutError: The check did not finish within the budget (it goes on running).
        """
        task = self.pending
        if task is None:
            task = asyncio.create_task(self.check())
            task.add_done_callback(self._finished)
            self.pending = task
        await asyncio.wait({task}, timeout=self.budget)
        if not task.done() or task.cancelled():
            raise TimeoutError
        return task.result()

    async def settle(self, grace: float) -> None:
        """Wait for the check in flight at most ``grace`` seconds, then cancel it and wait again.

        Returns within about ``2 * grace``. A cancelled check still waits, shielded, for its
        connection to close, and that waits for the statement: cancellation cannot interrupt a
        statement stuck in the driver's thread. If the check is still running after the second
        ``grace``, it is abandoned with a warning: its connection may then go back to a disposed
        pool and be finalized unclosed later. An exiting process can spare one connection better
        than it can hang its shutdown.

        If ``settle`` itself is cancelled, it cancels the check and re-raises without waiting.

        Args:
            grace: Seconds the check gets to finish on its own, and again once cancelled.

        Raises:
            CancelledError: ``settle`` itself was cancelled (the check is cancelled too).
        """
        task = self.pending
        if task is None:
            return
        try:
            await asyncio.wait({task}, timeout=grace)
            if task.done():
                return
            logger.warning(
                "a probe's database check was still running after %s s at shutdown; cancelling it",
                grace,
            )
            task.cancel()
            await asyncio.wait({task}, timeout=grace)
        except asyncio.CancelledError:
            task.cancel()
            raise
        if not task.done():
            logger.warning(
                "a probe's database check ignored its cancellation for %s s at shutdown; "
                "abandoning it and its connection",
                grace,
            )

    def _finished(self, task: asyncio.Task[T]) -> None:
        """Let the next call start a new check, and log the task's error so none goes unseen.

        Args:
            task: The check that just finished.
        """
        if self.pending is task:
            self.pending = None
        if task.cancelled():
            return
        # The check answers for every error it expects: this is a bug, and the probe may have
        # stopped waiting for it, so it is logged here (and taken, so asyncio does not warn).
        if (error := task.exception()) is not None:
            logger.error("a probe's database check failed", exc_info=error)
