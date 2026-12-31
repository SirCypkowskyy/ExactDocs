"""Routes that list, read, count and cancel jobs."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from exactdocs.ingestion.dtos import (
    CancelJobCommand,
    GetJobQuery,
    GetLibraryAccessQuery,
    JobList,
    JobListQuery,
    JobStats,
    JobStatsQuery,
    JobSummary,
    LatestJobs,
    LibraryAccess,
    ListJobsQuery,
    ListLibraryJobsQuery,
)
from exactdocs.ingestion.ports.driving import (
    CancelJob,
    GetJob,
    GetJobStats,
    GetLibraryAccess,
    ListJobs,
    ListLatestJobs,
    ListLibraryJobs,
)


def cancel_router(
    cancel_job: CancelJob, caller_name: Callable[..., Awaitable[str | None]]
) -> APIRouter:
    """Build the route that cancels a job.

    Args:
        cancel_job: Cancels a queued or running job.
        caller_name: The dependency naming the caller.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])

    @router.post("/jobs/{job_id}/cancel", name="cancel_job")
    async def cancel(job_id: str, by: Annotated[str | None, Depends(caller_name)]) -> JobSummary:
        """Cancel a queued or running job (contributor on its library; operators always may).

        A queued job is cancelled at once and never starts: its version stays as it was (or is
        never created, for a first import). A running job stops at its next step boundary: no
        version is left half replaced and no new embedding batch is sent after the one in
        flight; what it finished is kept (an embedding's vectors). Until it stops it answers
        `running` with `cancelled_at` set, and asking again answers the same. A job that ended
        (`succeeded`, `failed` or `cancelled`) answers 409 `job_finished`, with its `job_state`.

        Args:
            job_id: The job ID.
            by: Who cancels it.

        Returns:
            The job, `cancelled` or still `running` while it stops.
        """
        return await cancel_job(CancelJobCommand(job_id=job_id, by=by))

    return router


def read_router(
    get_job: GetJob,
    list_latest_jobs: ListLatestJobs,
    list_jobs: ListJobs,
    list_library_jobs: ListLibraryJobs,
    get_library_access: GetLibraryAccess,
) -> APIRouter:
    """Build the GET routes: jobs and whether a library is private.

    Args:
        get_job: Reads one job.
        list_latest_jobs: Lists the newest job of every (library, version).
        list_jobs: Lists a page of the jobs of every readable library.
        list_library_jobs: Lists a page of a library's jobs.
        get_library_access: Says whether a library has a stored credential.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])

    @router.get("/jobs", name="list_jobs")
    async def list_all(query: Annotated[ListJobsQuery, Query()]) -> JobList:
        """List the jobs of every library the caller may read, newest first unless sorted.

        Filter with `library`, `state`, `kind`, `origin` (`auto`: the instance queued it on its
        own; `manual`), `version`, `q`, `created_after` and `created_before`; `total` counts
        every match (never a job of a library hidden from the caller). `created_by` names the
        person whose request queued a job.

        Args:
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page, its next cursor and the total.
        """
        return await list_jobs(query)

    @router.get("/jobs/latest", name="list_latest_jobs")
    async def latest() -> LatestJobs:
        """List the newest import or refresh of every library version, in one call.

        Returns:
            That job of each (library, version).
        """
        return await list_latest_jobs()

    @router.get("/jobs/{job_id}", name="get_job")
    async def get_one(job_id: str) -> JobSummary:
        """Read a job: its state, its progress and the problems of its files.

        Args:
            job_id: The job ID.

        Returns:
            The job.
        """
        return await get_job(GetJobQuery(job_id=job_id))

    @router.get("/libraries/{owner}/{repo}/access", name="get_library_access")
    async def access(owner: str, repo: str) -> LibraryAccess:
        """Say whether the library's repository is private, and what it is read with.

        The answer names the kind of the stored credential, never the credential.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            Whether the library is private, and the kind of its credential.
        """
        return await get_library_access(GetLibraryAccessQuery(library=f"/{owner}/{repo}"))

    @router.get("/libraries/{owner}/{repo}/jobs", name="list_library_jobs")
    async def list_for_library(
        owner: str, repo: str, query: Annotated[JobListQuery, Query()]
    ) -> JobList:
        """List the library's jobs, newest first unless sorted, a page at a time.

        Filter with `state`, `kind`, `version`, `q`, `created_after` and `created_before`.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            query: The filters, the sort, the page size and the cursor of the previous page.

        Returns:
            The page, the cursor of the next one and the total.
        """
        return await list_library_jobs(
            ListLibraryJobsQuery(library=f"/{owner}/{repo}", **query.model_dump(exclude_unset=True))
        )

    return router


def build_stats_router(
    *, get_job_stats: GetJobStats, require_operator: Callable[..., Awaitable[object]]
) -> APIRouter:
    """Expose the job statistics, for operators: they count the jobs of every library.

    Self-contained (its own ``/stats`` prefix and route), so other statistics routers sit next
    to it without touching it.

    Args:
        get_job_stats: Counts the jobs queued per UTC day.
        require_operator: Refuses (403) a caller that is not an operator.

    Returns:
        The router.
    """
    router = APIRouter(
        prefix="/stats", tags=["ingestion"], dependencies=[Depends(require_operator)]
    )

    @router.get("/jobs", name="get_job_stats")
    async def job_stats(query: Annotated[JobStatsQuery, Query()]) -> JobStats:
        """Count the jobs queued on each UTC day from `from` to `to`, by state and by kind.

        Every day of the range is listed, a day without jobs counting 0, and each day lists
        every state and every kind. A job counts on the day it was queued, in the state it is
        in now. Only `bucket=day` exists. The range is at most 366 days; one that ends before
        it starts or is longer is a 422 `invalid_range`. Operators only (a session or an API
        token of an `admin`): the counts cover every library.

        Args:
            query: The bucket and the days.

        Returns:
            One entry per day, oldest first.
        """
        return await get_job_stats(query)

    return router
