"""Submit the queued jobs to the runner."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import JobRepository, JobRunner
from exactdocs.ingestion.use_cases._jobs._running._queued import submit_queued


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmitQueuedJobsUseCase:
    """Implements ``ports.driving.SubmitQueuedJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    runner: JobRunner
    """What runs queued jobs."""

    async def __call__(self) -> None:
        """Submit every queued job, oldest first: one the runner did not take when queued runs."""
        await submit_queued(self.jobs, self.runner, ())
