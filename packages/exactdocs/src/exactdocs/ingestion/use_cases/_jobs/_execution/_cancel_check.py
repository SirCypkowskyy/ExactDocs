"""The check a running job makes between its steps: did someone cancel it?"""

from dataclasses import dataclass

from exactdocs.ingestion.errors import JobCancelledError
from exactdocs.ingestion.models import JobId
from exactdocs.ingestion.ports.driven import JobRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelCheck:
    """Tells a running job, between its steps, whether someone cancelled it."""

    jobs: JobRepository
    """Where the job is stored."""
    job_id: JobId
    """The running job."""

    async def __call__(self) -> None:
        """Raise when someone asked to cancel the job.

        Raises:
            JobCancelledError: The job is to stop here, at a step boundary.
        """
        job = await self.jobs.get(self.job_id)
        if job is not None and job.cancel_requested:
            raise JobCancelledError(self.job_id)
