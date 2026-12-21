"""The checkpoints of a handler run without durable steps: each step just runs."""

from collections.abc import Awaitable, Callable

from exactdocs.ingestion.use_cases._jobs._execution._steps import stop_if_cancelled


class NoCheckpoints:
    """The default ``Checkpoints``: every step runs, nothing survives a crash.

    A cancelled job stops before its next step, as with ``StopOnCancel``.
    """

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Run the step, unless the job was cancelled; nothing is recorded.

        Args:
            name: The step's name.
            run: Runs the step.

        Returns:
            What ``run`` returned.
        """
        del name
        await stop_if_cancelled()
        return await run()
