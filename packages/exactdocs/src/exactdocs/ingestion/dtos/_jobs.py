"""A job: its summary and page, enqueueing, reading and cancelling one, libraries by sync state."""

from collections.abc import Collection
from datetime import datetime
from typing import Self

from pydantic import Field

from exactdocs.ingestion.constants import (
    ERROR_CODE,
)
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.models import (
    FileProblem,
    Job,
    JobState,
    Person,
    ProblemCode,
    RefKind,
    VersionOrigin,
)
from exactdocs_kernel import (
    Page,
)


class FileProblemSummary(Dto):
    """A problem with a file: skipped (`is_skip`) or imported with a note. `code` is stable."""

    path: str
    """The file's repository path; empty for a problem of the whole import."""
    code: ProblemCode
    """What kind of problem it is."""
    reason: str
    """A sentence for people; may change, branch on `code`."""
    is_skip: bool
    """False when the file was imported despite the problem."""

    @classmethod
    def from_model(cls, problem: FileProblem) -> Self:
        """Map a domain value.

        Args:
            problem: The problem.

        Returns:
            The problem at the boundary.
        """
        return cls(
            path=problem.path,
            code=problem.code,
            reason=problem.reason,
            is_skip=problem.code.is_skip,
        )


class PersonSummary(Dto):
    """A person as the jobs show them: their account's ID and user name, nothing else."""

    id: str
    """The account's stable ID."""
    username: str
    """The account's user name, as it was when they asked."""
    via: str | None = None
    """`mcp` when they asked through an MCP client (an agent's `add_docs`); null for the web UI
    and REST."""

    @classmethod
    def of(cls, person: Person | None) -> Self | None:
        """Map a person, if there is one.

        Args:
            person: The person, or ``None``.

        Returns:
            Their summary, or ``None``.
        """
        return (
            None if person is None else cls(id=person.id, username=person.username, via=person.via)
        )


class JobSummary(Dto):
    """A job and how far it got. ``total`` is 0 until the job knows its size."""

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
    commit_sha: str | None
    """The commit `version` was pinned to, if any."""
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
    problems: list[FileProblemSummary]
    """The files skipped or imported with a note."""
    chunked: int
    """Chunk sets cut by an import: one per distinct new file content."""
    reused: int
    """Articles whose chunk set an earlier import had stored (files, not blobs). For `embed`, the
    chunks another job embedded while this one ran (files shared with another library); they
    count in `done` too, so a succeeded `embed` job has `done` = `total`."""
    parsed: int = Field(default=0)
    """Articles an import parsed."""
    taken: int = Field(default=0)
    """Articles an import did not parse: an earlier import had stored the same file at the same path
    with the same parser, so its title, front matter and text were taken from the catalog (tags
    are derived again).
    """
    error: str | None
    """Why the job failed, for people; null unless it failed."""
    error_code: str | None = Field(description=ERROR_CODE)
    """The stable code of `error`; its schema description is ``ERROR_CODE``."""
    origin: VersionOrigin = Field(default=VersionOrigin.MANUAL)
    """`auto` when the instance queued it on its own (the scheduled check, a repository's
    webhook, the embedding of what an import stored), `manual` otherwise."""
    created_by: PersonSummary | None = None
    """The person whose request queued the job; null for the instance's own work (`auto`), the
    command line, and jobs queued before ExactDocs recorded who queued them."""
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
        """Map a domain entity to its boundary representation.

        Args:
            job: The job.
            cancellable: Whether the caller may cancel it now.

        Returns:
            The job at the boundary, with its problems.
        """
        return cls(
            id=job.id,
            kind=job.kind,
            library=job.library,
            version=job.version,
            commit_sha=job.commit_sha,
            state=job.state,
            done=job.done,
            total=job.total,
            problems=[FileProblemSummary.from_model(p) for p in job.problems],
            chunked=job.chunked,
            reused=job.reused,
            parsed=job.parsed,
            taken=job.taken,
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


class EnqueueJobCommand(Dto):
    """Queue a job of ``kind`` for a library (and optionally one version of it)."""

    kind: str = Field(min_length=1)
    """What the job does; a kind no handler is registered for is refused."""
    library: str = Field(min_length=1)
    """The library ID, `/owner/repo`."""
    version: str | None = Field(default=None, min_length=1)
    """The ref of the version the job is for; null for a job of the whole library."""
    commit_sha: str | None = Field(default=None, min_length=1)
    """The commit `version` is pinned to, if any."""
    ref_kind: RefKind | None = Field(default=None)
    """What `version` is."""
    origin: VersionOrigin = Field(default=VersionOrigin.MANUAL)
    """Given to the version by its first import: `auto` ones may be pruned."""


class GetJobQuery(Dto):
    """Look up one job by its ID."""

    job_id: str = Field(min_length=1)
    """The job ID."""


class CancelJobCommand(Dto):
    """Cancel a queued or running job."""

    job_id: str = Field(min_length=1)
    """The job ID."""
    by: str | None = Field(default=None)
    """The user name of who cancels it; null for the instance itself."""


class SyncStatesQuery(Dto):
    """Which libraries to find by the state of their latest sync."""

    states: list[JobState] = Field(min_length=1)
    """The states the library's newest `import` or `refresh` job may be in."""


class LibrariesInSyncStates(Dto):
    """The libraries the caller may read whose latest sync is in one of the states asked for."""

    libraries: list[str]
    """Their IDs, case-folded and sorted; a library that never synced is in none."""
