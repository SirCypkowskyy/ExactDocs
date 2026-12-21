"""Checkpoints that stop a cancelled job before its next step."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import Checkpoints
from exactdocs.ingestion.use_cases._jobs._execution._steps import stop_if_cancelled


@dataclass(frozen=True, slots=True, kw_only=True)
class StopOnCancel:
    """Implements ``ports.driven.Checkpoints``: ``inner``'s steps, the job stopping between them.

    Before each step it reads whether someone cancelled the job running in this task; if so it
    raises ``JobCancelledError`` instead of starting the step. Every step that ran is complete
    (a version activated, a batch of vectors stored), so the job stops with nothing half done,
    and ``RunJob`` records it ``cancelled``. Not for steps run inside another durable step (a
    re-import within a ``reprocess``'s version step): those finish with their step.
    """

    inner: Checkpoints
    """The durable steps (DBOS's), or steps that only run."""

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Run the step through ``inner``, unless the job was cancelled.

        Args:
            name: The step's name.
            run: Runs the step.

        Returns:
            What ``run`` returned, now or on the run that completed the step.
        """
        await stop_if_cancelled()
        return await self.inner.step(name, run)
