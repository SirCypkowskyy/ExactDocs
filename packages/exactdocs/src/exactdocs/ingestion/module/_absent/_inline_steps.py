"""Checkpoints that run each step inline, recording nothing."""

from collections.abc import Awaitable, Callable


class InlineSteps:
    """``Checkpoints`` that only run each step: for work done inside another durable step."""

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Run the step; nothing is recorded.

        Args:
            name: The step's name.
            run: Runs the step.

        Returns:
            What ``run`` returned.
        """
        del name
        return await run()
