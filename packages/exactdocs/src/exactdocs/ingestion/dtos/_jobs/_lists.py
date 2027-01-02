"""Lists of jobs: the list queries and their page, and each library's latest job."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Annotated, Self

from pydantic import Field, StringConstraints, WithJsonSchema, field_validator

from exactdocs.ingestion.constants._dtos import ERROR_CODE
from exactdocs.ingestion.constants._jobs import JOB_SORT_FIELDS
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._jobs._summaries import JobSummary, PersonSummary
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import Job, JobFilter, VersionOrigin
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MAX_NAME,
    MAX_OFFSET,
    Page,
    sort_schema,
)

type JobSort = Annotated[
    str, StringConstraints(max_length=MAX_NAME), WithJsonSchema(sort_schema(JOB_SORT_FIELDS))
]
"""A sort of jobs as a request names it, by a field of ``JOB_SORT_FIELDS``. The value stays the
text that was sent, and the use case answers an unknown field with a 422."""


class JobList(Dto):
    """A page of jobs, newest first unless sorted otherwise."""

    jobs: list[JobSummary]
    """The jobs in the requested order (highest ID, so newest, first by default)."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many jobs match the filters, across every page; never counts a hidden library."""

    @classmethod
    def from_page(cls, page: Page[Job], *, cancellable: Collection[str] = ()) -> Self:
        """Map a page of domain entities.

        Args:
            page: The jobs and the cursor of the next page.
            cancellable: The IDs of the jobs the caller may cancel now.

        Returns:
            The page at the boundary.
        """
        return cls(
            jobs=[
                JobSummary.from_model(job, cancellable=job.id in cancellable) for job in page.items
            ],
            next_cursor=page.next_cursor,
            total=len(page.items) if page.total is None else page.total,
        )


class LatestJob(Dto):
    """The newest job of one version of a library, light enough to list for every library."""

    id: str
    """The job ID, for `/jobs/{id}`."""
    kind: JobKind
    """What the job does."""
    library: str
    """The library ID, `/owner/repo`."""
    version: str | None
    """The ref of the version the job is for; null for a job of the whole library."""
    state: JobState
    """`queued` and `running` jobs are unfinished; `succeeded`, `failed` and `cancelled` ones are
    done. A running job someone cancelled stays `running` (with `cancelled_at` set) until it
    stops at its next step boundary.
    """
    done: int
    """How much of `total` is done."""
    total: int
    """The job's size, 0 until it is known: files for an import, versions for `reprocess`,
    `retag` and `rechunk`, chunks for `embed`, cleanup steps for `collect`.
    """
    skipped: int
    """How many files the job skipped; see `/jobs/{id}`."""
    error: str | None
    """Why the job failed, for people; null unless it failed."""
    error_code: str | None = Field(description=ERROR_CODE)
    """The stable code of `error`; its schema description is ``ERROR_CODE``."""
    origin: VersionOrigin = Field(default=VersionOrigin.MANUAL)
    """`auto` when the instance queued it on its own, `manual` otherwise."""
    created_by: PersonSummary | None = None
    """The person whose request queued the job; null when no person did (or before it was
    recorded)."""
    created_at: datetime
    """When the job was queued."""
    started_at: datetime | None
    """When the job last started running; null while it waits."""
    finished_at: datetime | None
    """When the job ended; null while it is unfinished."""
    cancelled_by: str | None = None
    """The user name of who cancelled the job; null unless someone did."""
    cancelled_at: datetime | None = None
    """When someone asked to cancel the job; null unless someone did."""
    cancellable: bool = False
    """Whether the caller may cancel the job now: it is queued or running, nobody cancelled it
    yet, and the caller has the `contributor` role on its library (operators always have).
    """

    @classmethod
    def from_model(cls, job: Job, *, cancellable: bool = False) -> Self:
        """Map a domain entity, keeping the count of skipped files, not the files.

        Args:
            job: The job.
            cancellable: Whether the caller may cancel it now.

        Returns:
            The job at the boundary, without its problems.
        """
        return cls(
            id=job.id,
            kind=job.kind,
            library=job.library,
            version=job.version,
            state=job.state,
            done=job.done,
            total=job.total,
            skipped=job.skipped_count,
            error=job.error,
            error_code=job.error_code,
            origin=job.origin,
            created_by=PersonSummary.of(job.created_by),
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            cancelled_by=job.cancelled_by,
            cancelled_at=job.cancelled_at,
            cancellable=cancellable,
        )


class LatestJobs(Dto):
    """The newest job of every (library, version), ordered by library and version."""

    jobs: list[LatestJob]
    """One job per (library, version); the jobs of a whole library count as one version."""
    no_access: list[str]
    """The libraries among them that a GitHub App read which is not connected any more: they keep
    what was imported, and no sync of theirs can succeed."""


type RequestedJobKind = Annotated[
    str,
    WithJsonSchema(
        {
            "type": "string",
            "enum": [kind.value for kind in JobKind],
            "description": "A job kind (see JobKind); a kind no job has matches nothing.",
        }
    ),
]
"""A job kind a list filters by. The schema lists every kind, and the value stays the text that
was sent: a kind no job has matches nothing (decision 4 of docs/decisions/closed-value-sets.md)."""


class JobListQuery(Dto):
    """How a list of jobs is filtered, sorted and paged; every filter that is set must match."""

    state: list[JobState] | None = Field(
        default=None,
        description="Only jobs in one of these states; repeat the parameter for several.",
    )
    """Only jobs in one of these states."""
    kind: list[RequestedJobKind] | None = Field(
        default=None,
        description="Only jobs of one of these kinds; repeat the parameter for several.",
    )
    """Only jobs of one of these kinds."""
    origin: list[VersionOrigin] | None = Field(
        default=None,
        description=(
            "Only jobs with one of these origins: `auto` (the instance queued it on its own) or "
            "`manual`; repeat the parameter for both."
        ),
    )
    """Only jobs with one of these origins."""
    version: str | None = Field(
        default=None, max_length=MAX_NAME, description="Only jobs for this exact ref."
    )
    """Only jobs for this exact ref."""
    q: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description="Only jobs whose library, version or error contains this text (any case).",
    )
    """Text filter on the library, the version and the error."""
    created_after: datetime | None = None
    """Only jobs queued at or after this time (ISO 8601; no offset means UTC)."""
    created_before: datetime | None = None
    """Only jobs queued before this time (ISO 8601; no offset means UTC)."""
    sort: JobSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. "
            "Default: `-id` (newest first). An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists each field of ``JOB_SORT_FIELDS``."""
    limit: Annotated[int, Field(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT
    """How many jobs the page holds at most."""
    cursor: str | None = None
    """The `next_cursor` of the previous page, which only works with the same `sort` and filters;
    null for the first page."""
    offset: Annotated[int, Field(ge=0, le=MAX_OFFSET)] | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""

    def to_model(self, libraries: frozenset[str] | None) -> JobFilter:
        """Build the store filter within the caller's readable libraries.

        Args:
            libraries: The allowed libraries, or None for unrestricted access.

        Returns:
            The requested filters without pagination or sorting.
        """
        return JobFilter(
            libraries=libraries,
            states=frozenset(self.state or ()),
            kinds=frozenset(self.kind or ()),
            origins=frozenset(self.origin or ()),
            version=self.version,
            text=self.q,
            created_after=self.created_after,
            created_before=self.created_before,
        )

    @field_validator("created_after", "created_before")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        """Read a time without an offset as UTC.

        Args:
            value: The time as sent.

        Returns:
            The time with an offset, or ``None``.
        """
        return value if value is None or value.tzinfo else value.replace(tzinfo=UTC)


class ListLibraryJobsQuery(JobListQuery):
    """One page of a library's jobs, filtered and sorted."""

    library: str = Field(min_length=1)
    """The library ID, `/owner/repo`."""


class ListJobsQuery(JobListQuery):
    """One page of the jobs of every library the caller may read, filtered and sorted."""

    library: str | None = Field(
        default=None, min_length=1, description="Only jobs of this library, `/owner/repo`."
    )
    """Only jobs of this library."""
