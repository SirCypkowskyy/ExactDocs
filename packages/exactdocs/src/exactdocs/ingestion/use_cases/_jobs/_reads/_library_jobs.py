"""List one library's jobs."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import JobList, ListLibraryJobsQuery
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._jobs._reads._pages import job_page


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibraryJobsUseCase:
    """Implements ``ports.driving.ListLibraryJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListLibraryJobsQuery) -> JobList:
        """List a page of the library's jobs, filtered and sorted (newest first by default).

        Args:
            query: The library, the filters, the sort, the page size and the cursor.

        Returns:
            The page, the cursor of the next one when there is one, and the count of every match.
        """
        await require_role(self.access, query.library, Access.READ)
        return await job_page(self.jobs, self.access, query, frozenset({query.library}))
