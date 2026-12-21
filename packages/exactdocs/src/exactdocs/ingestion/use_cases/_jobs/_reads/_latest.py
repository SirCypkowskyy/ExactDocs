"""List each library's latest job."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import LatestJob, LatestJobs
from exactdocs.ingestion.kinds import IMPORT_KINDS
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._jobs._reads._cancellable import cancellable_ids


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLatestJobsUseCase:
    """Implements ``ports.driving.ListLatestJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self) -> LatestJobs:
        """List the newest job of every (library, version), without their skipped files.

        Returns:
            The newest import or refresh of each (library, version).
        """
        # ponytail: not paged; one row per imported version, fine until thousands exist.
        # Only imports are syncs; a collection job has no version and is no state of a library.
        latest = [job for job in await self.jobs.list_latest() if job.kind in IMPORT_KINDS]
        readable = await self.access.readable([job.library for job in latest])
        shown = [job for job in latest if job.library.casefold() in readable]
        cancellable = await cancellable_ids(self.access, shown)
        return LatestJobs(
            jobs=[LatestJob.from_model(job, cancellable=job.id in cancellable) for job in shown]
        )
