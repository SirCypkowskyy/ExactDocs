"""Cancel a job."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import CancelJobCommand, JobSummary
from exactdocs.ingestion.errors import JobFinishedError, JobNotFoundError
from exactdocs.ingestion.kinds import JobState
from exactdocs.ingestion.models import Access, JobId
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelJobUseCase:
    """Implements ``ports.driving.CancelJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: CancelJobCommand) -> JobSummary:
        """Cancel a queued job at once, or ask a running one to stop at its next step.

        The request is one atomic write (``JobRepository.cancel``): a job that ends meanwhile
        is reported as it ended. Nothing else is stopped: the embedding an import would have
        queued, say, is a job of its own.

        Args:
            command: The job's ID and who cancels it.

        Returns:
            The job: ``cancelled``, or ``running`` with ``cancelled_at`` while it stops.

        Raises:
            JobNotFoundError: No job has that ID, or its library is hidden from the caller.
            JobFinishedError: The job has ended already (also when it was cancelled before).
        """
        job = await self.jobs.get(JobId(command.job_id))
        if job is None or not await self.access.allows(job.library, Access.READ):
            raise JobNotFoundError(command.job_id)
        await require_role(self.access, job.library, Access.CONTRIBUTE)
        now = self.clock.now()
        job.cancelling(command.by, now)  # refuses a job that has ended
        after = await self.jobs.cancel(job.id, by=command.by, now=now)
        if after is None:
            raise JobNotFoundError(command.job_id)
        if after.finished and after.state is not JobState.CANCELLED:  # it ended meanwhile
            raise JobFinishedError(after.id, after.state)
        return JobSummary.from_model(after)
