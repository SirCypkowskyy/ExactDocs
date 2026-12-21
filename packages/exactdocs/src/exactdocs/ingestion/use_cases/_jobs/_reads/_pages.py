"""One page of jobs, sorted and filtered, for the job lists."""

from exactdocs.ingestion.constants import JOB_SORT_FIELDS
from exactdocs.ingestion.dtos import JobList, JobListQuery
from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._jobs._reads._cancellable import cancellable_ids
from exactdocs_kernel import Page, decode_sort_cursor, encode_sort_cursor, page_offset, parse_sort


async def job_page(
    jobs: JobRepository,
    access: AccessPolicy,
    query: JobListQuery,
    libraries: frozenset[str] | None,
) -> JobList:
    """Read the page of jobs a query asks for, inside ``libraries``.

    Args:
        jobs: Where jobs are stored.
        access: Decides which of the jobs the caller may cancel.
        query: The filters, the sort, the page size and the cursor.
        libraries: The libraries as spelled in their jobs that the caller may read; ``None`` when
            the caller's reach was not narrowed.

    Returns:
        The page, its next cursor and the count of every match.
    """
    sort = parse_sort(query.sort, allowed=JOB_SORT_FIELDS, default="-id")
    skip = page_offset(cursor=query.cursor, offset=query.offset)
    after = (
        decode_sort_cursor(query.cursor, sort, key_field="id") if query.cursor is not None else None
    )
    job_filter = query.to_model(libraries)
    found = await jobs.search(
        job_filter,
        sort=sort,
        after=after,
        offset=skip,
        limit=query.limit + 1,  # one more than asked tells whether another page follows
    )
    page = list(found[: query.limit])
    more = len(found) > query.limit
    last = page[-1] if more else None
    return JobList.from_page(
        Page(
            items=page,
            next_cursor=(
                None
                if last is None
                else encode_sort_cursor(
                    sort, key_field="id", value=_job_value(last, sort.field), key=last.id
                )
            ),
            total=await jobs.count(job_filter),
        ),
        cancellable=await cancellable_ids(access, page),
    )


def _job_value(job: Job, field: str) -> str:
    """Return a job's value of a sort field, as the store compares it.

    Args:
        job: The job.
        field: One of ``JOB_SORT_FIELDS``.

    Returns:
        The ID, the creation time as stored (UTC, microseconds), the state, the kind or the library.
    """
    return {
        "id": job.id,
        "created_at": job.created_at.isoformat(timespec="microseconds"),
        "state": job.state.value,
        "kind": job.kind,
        "library": job.library,
    }[field]
