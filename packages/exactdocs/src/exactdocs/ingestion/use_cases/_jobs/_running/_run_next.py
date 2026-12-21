"""Run the next queued job."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.ports.driven import JobHandler, JobRepository
from exactdocs.ingestion.use_cases._jobs._execution._steps import run_started
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class RunNextJobUseCase:
    """Implements ``ports.driving.RunNextJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind."""

    async def __call__(self) -> bool:
        """Claim the next job that may run, run it, and record how it ended.

        Returns:
            True when a job ran, whether it succeeded or failed.
        """
        job = await self.jobs.claim_next(self.clock.now())
        if job is None:
            return False
        await run_started(self.jobs, self.clock, self.handlers, job)
        return True
