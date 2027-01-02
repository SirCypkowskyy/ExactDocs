"""List each library's latest job."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import LatestJob, LatestJobs
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._github_app._libraries._lost import LostLibraries
from exactdocs.ingestion.use_cases._jobs._reads._cancellable import cancellable_ids


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLatestJobsUseCase:
    """Implements ``ports.driving.ListLatestJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""
    lost: LostLibraries
    """Finds the libraries that nothing reads any more."""

    async def __call__(self) -> LatestJobs:
        """List the newest job of every (library, version), without their skipped files.

        Returns:
            The newest import or refresh of each (library, version), and the libraries of them that
            cannot be read any more.
        """
        # ponytail: not paged; one row per imported version, fine until thousands exist.
        latest = await self.jobs.list_latest()
        readable = await self.access.readable([job.library for job in latest])
        shown = [job for job in latest if job.library.casefold() in readable]
        cancellable = await cancellable_ids(self.access, shown)
        lost = await self.lost.ids()
        return LatestJobs(
            jobs=[LatestJob.from_model(job, cancellable=job.id in cancellable) for job in shown],
            no_access=sorted({job.library for job in shown if job.library.casefold() in lost}),
        )
