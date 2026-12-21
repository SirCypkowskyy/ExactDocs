"""List the jobs of every library the caller may read."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import JobList, ListJobsQuery
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._jobs._reads._pages import job_page


@dataclass(frozen=True, slots=True, kw_only=True)
class ListJobsUseCase:
    """Implements ``ports.driving.ListJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListJobsQuery) -> JobList:
        """List a page of the jobs of the libraries the caller may read.

        Permissions apply first: the jobs of a hidden library are in no page and in no count.

        Args:
            query: The filters, the sort, the page size and the cursor.

        Returns:
            The page, the cursor of the next one when there is one, and the count of every match.
        """
        stored = [
            library
            for library in await self.jobs.libraries()
            if query.library is None or library.casefold() == query.library.casefold()
        ]
        readable = await self.access.readable(stored)
        return await job_page(
            self.jobs,
            self.access,
            query,
            frozenset(library for library in stored if library.casefold() in readable),
        )
