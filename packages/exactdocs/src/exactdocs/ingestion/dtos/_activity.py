"""Job activity: the list queries, each library's latest job and the daily statistics."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, field_validator

from exactdocs.ingestion.constants import (
    ERROR_CODE,
    JOB_KINDS,
    JOB_SORT_FIELDS,
    MAX_STATS_DAYS,
)
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._jobs import PersonSummary
from exactdocs.ingestion.models import (
    Job,
    JobDayCount,
    JobState,
    VersionOrigin,
)
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MAX_NAME,
    MAX_OFFSET,
)


class LatestJob(Dto):
    """The newest job of one version of a library, light enough to list for every library."""

    id: str
    """The job ID, for `/jobs/{id}`."""
    kind: str
    """What the job does: `import`, `refresh`, `reprocess`, `retag`, `rechunk`, `collect`,
    `embed` or `push`.
    """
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


class JobListQuery(Dto):
    """How a list of jobs is filtered, sorted and paged; every filter that is set must match."""

    state: list[JobState] | None = Field(
        default=None,
        description="Only jobs in one of these states; repeat the parameter for several.",
    )
    """Only jobs in one of these states."""
    kind: list[str] | None = Field(
        default=None,
        description="Only jobs of one of these kinds (`import`, `embed`, ...); repeatable.",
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
    sort: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description=(
            f"Sort by one of {', '.join(JOB_SORT_FIELDS)}; prefix `-` for descending. "
            "Default: `-id` (newest first). An unknown field is a 422."
        ),
    )
    """The sort field; its schema description names ``JOB_SORT_FIELDS``."""
    limit: Annotated[int, Field(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT
    """How many jobs the page holds at most."""
    cursor: str | None = None
    """The `next_cursor` of the previous page, which only works with the same `sort` and filters;
    null for the first page."""
    offset: Annotated[int, Field(ge=0, le=MAX_OFFSET)] | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""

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


class JobStatsQuery(Dto):
    """Which UTC days the job statistics cover, both included; at most ``MAX_STATS_DAYS``."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    bucket: Literal["day"] = "day"
    """How jobs are grouped: `day` (UTC days) is the only bucket."""
    start: date | None = Field(
        default=None,
        alias="from",
        description=(
            "The first UTC day counted (`YYYY-MM-DD`); default: 29 days before `to`. At most "
            f"{MAX_STATS_DAYS} days are counted at once."
        ),
    )
    """The first day counted, sent as `from`; its schema description names ``MAX_STATS_DAYS``."""
    end: date | None = Field(
        default=None,
        alias="to",
        description="The last UTC day counted (`YYYY-MM-DD`), included; default: today (UTC).",
    )
    """The last day counted, sent as `to`."""


class JobDayStats(Dto):
    """The jobs queued on one UTC day, counted by the state they are in now and by kind."""

    day: date
    """The UTC day the jobs were queued on."""
    total: int
    """How many jobs were queued that day."""
    by_state: dict[JobState, int]
    """How many of them are in each state now; every state is listed, 0 included."""
    by_kind: dict[str, int]
    """How many of them are of each kind; every kind is listed, 0 included."""


class JobStats(Dto):
    """Jobs per UTC day, every day of the range listed (a day without jobs counts 0)."""

    bucket: Literal["day"]
    """How the jobs are grouped: `day`."""
    start: date = Field(serialization_alias="from")
    """The first day counted, as `from`."""
    end: date = Field(serialization_alias="to")
    """The last day counted, included, as `to`."""
    days: list[JobDayStats]
    """One entry per day from `from` to `to`, oldest first."""

    @classmethod
    def of(cls, counts: Sequence[JobDayCount], *, start: date, end: date) -> Self:
        """Spread the counts over every day of the range, zero-filling the days without jobs.

        Args:
            counts: The counts per (day, state, kind) that have jobs.
            start: The first day.
            end: The last day, included.

        Returns:
            The statistics, one entry per day.
        """
        kinds = list(JOB_KINDS) + sorted({c.kind for c in counts} - set(JOB_KINDS))
        days: dict[date, tuple[dict[JobState, int], dict[str, int]]] = {}
        day = start
        while day <= end:
            days[day] = (dict.fromkeys(JobState, 0), dict.fromkeys(kinds, 0))
            day = date.fromordinal(day.toordinal() + 1)
        for count in counts:
            if count.day in days:
                by_state, by_kind = days[count.day]
                by_state[count.state] += count.count
                by_kind[count.kind] += count.count
        return cls(
            bucket="day",
            start=start,
            end=end,
            days=[
                JobDayStats(
                    day=day,
                    total=sum(by_state.values()),
                    by_state=by_state,
                    by_kind=by_kind,
                )
                for day, (by_state, by_kind) in days.items()
            ],
        )
