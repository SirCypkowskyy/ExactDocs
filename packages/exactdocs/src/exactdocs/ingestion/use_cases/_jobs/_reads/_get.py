"""Read one job."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import GetJobQuery, JobSummary
from exactdocs.ingestion.errors import JobNotFoundError
from exactdocs.ingestion.models import Access, JobId
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._jobs._reads._cancellable import cancellable_ids


@dataclass(frozen=True, slots=True, kw_only=True)
class GetJobUseCase:
    """Implements ``ports.driving.GetJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetJobQuery) -> JobSummary:
        """Fetch one job by its ID.

        Args:
            query: The job's ID.

        Returns:
            The job.

        Raises:
            JobNotFoundError: No job has that ID.
        """
        job = await self.jobs.get(JobId(query.job_id))
        if job is None or not await self.access.allows(job.library, Access.READ):
            raise JobNotFoundError(query.job_id)
        return JobSummary.from_model(
            job, cancellable=job.id in await cancellable_ids(self.access, [job])
        )
