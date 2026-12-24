"""``InMemoryCheckpoints``: finished steps, pickled as DBOS stores them."""

import pickle  # ruff: ignore[suspicious-pickle-import] - step results round-trip as DBOS's do
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Self, cast


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- replay position
class InMemoryCheckpoints:
    """``Checkpoints`` that keep the results of one job's completed steps, as DBOS does.

    ``resumed()`` returns the checkpoints of the next run of the same job: it replays the
    completed steps in order, then runs the rest. Results are pickled and read back as DBOS
    stores them: a later step cannot change them, and a type moved off its path fails (#877).
    """

    completed: list[tuple[str, object]] = field(default_factory=list)
    """Name and result of each completed step, in order."""
    ran: list[str] = field(default_factory=list)
    """The steps that really ran (not replayed), in order."""
    _next: int = 0
    """Index of the next step to replay; past the end, steps run."""

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Replay the step if this job completed it before, else run and record it.

        Args:
            name: The step's name.
            run: Runs the step.

        Returns:
            A copy of the recorded result, or what ``run`` returned.

        Raises:
            AssertionError: The job took another step than on its earlier run.
        """
        if self._next < len(self.completed):
            recorded, result = self.completed[self._next]
            if recorded != name:
                message = f"step {self._next} was {recorded!r}, not {name!r}"
                raise AssertionError(message)
            self._next += 1
            # The step of this name recorded a T: a job takes the same steps on every run.
            return cast("T", pickle.loads(pickle.dumps(result)))  # ruff: ignore[suspicious-pickle-usage] - own bytes
        self.ran.append(name)
        value = await run()
        self.completed.append((name, pickle.loads(pickle.dumps(value))))  # ruff: ignore[suspicious-pickle-usage] - own bytes
        self._next += 1
        return value

    def resumed(self) -> Self:
        """Return the checkpoints of the job's next run, after a crash.

        Returns:
            Checkpoints that replay the steps completed so far.
        """
        return type(self)(completed=list(self.completed))
