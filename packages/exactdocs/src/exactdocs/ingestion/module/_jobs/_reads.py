"""Reading jobs, listing them and cancelling one."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.ports.driving import (
    CancelJob,
    GetJob,
    GetJobStats,
    ListJobs,
    ListLatestJobs,
    ListLibrariesInSyncStates,
    ListLibraryJobs,
)
from exactdocs.ingestion.use_cases import (
    CancelJobUseCase,
    GetJobStatsUseCase,
    GetJobUseCase,
    ListJobsUseCase,
    ListLatestJobsUseCase,
    ListLibrariesInSyncStatesUseCase,
    ListLibraryJobsUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class JobReads:
    """The ports that read jobs, and the one that cancels a job."""

    get_job: GetJob
    """Reads one job."""
    get_job_stats: GetJobStats
    """Counts the jobs queued per UTC day, by state and by kind."""
    list_latest_jobs: ListLatestJobs
    """Lists the newest job of every (library, version)."""
    list_jobs: ListJobs
    """Lists a page of the jobs of every readable library."""
    list_libraries_in_sync_states: ListLibrariesInSyncStates
    """Names the readable libraries whose latest sync is in given states."""
    list_library_jobs: ListLibraryJobs
    """Lists a page of a library's jobs."""
    cancel_job: CancelJob
    """Cancels a queued or running job."""

    @classmethod
    def build(cls, *, jobs: JobRepository, clock: Clock, access: AccessPolicy) -> Self:
        """Build the ports over the job repository.

        Args:
            jobs: Where jobs are stored.
            clock: Tells the time.
            access: Library roles.

        Returns:
            The ports.
        """
        return cls(
            get_job=GetJobUseCase(jobs=jobs, access=access),
            get_job_stats=GetJobStatsUseCase(jobs=jobs, clock=clock),
            list_latest_jobs=ListLatestJobsUseCase(jobs=jobs, access=access),
            list_jobs=ListJobsUseCase(jobs=jobs, access=access),
            list_libraries_in_sync_states=ListLibrariesInSyncStatesUseCase(
                jobs=jobs, access=access
            ),
            list_library_jobs=ListLibraryJobsUseCase(jobs=jobs, access=access),
            cancel_job=CancelJobUseCase(jobs=jobs, clock=clock, access=access),
        )
