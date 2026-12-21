"""A long task for one library and how far it got."""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Self

from exactdocs.ingestion.constants import MAX_JOB_NOTES
from exactdocs.ingestion.errors import InvalidProgressError, JobFinishedError
from exactdocs.ingestion.kinds import JobKind, JobState, RefKind, VersionOrigin
from exactdocs.ingestion.models._jobs._fields import JobId
from exactdocs.ingestion.models._jobs._problems import FileProblem, ProblemCode
from exactdocs.ingestion.models._jobs._truncation import capped, skipped
from exactdocs.ingestion.models._libraries._records import Person


@dataclass(frozen=True, slots=True, kw_only=True)
class Job:
    """A long task for one library (optionally one version) and how far it got.

    ``total`` is 0 until the job knows its size. ``chunked`` and ``reused`` count the articles an
    import cut into chunks and those whose chunks an earlier import had already stored (for an
    ``embed`` job, ``reused`` counts the chunks another job embedded meanwhile, within ``done``);
    ``parsed`` and ``taken`` the articles it parsed and those it took as an earlier import had
    stored them.
    ``commit_sha`` is the commit the job's ``version`` was pinned to when it was queued,
    ``ref_kind`` what ``version`` is (a tag, a branch or a bare commit) as resolved then.
    Every transition returns a new job.
    """

    id: JobId
    """Time-ordered: a later job has a greater ID."""
    kind: JobKind
    """What the job does. A running job of an unknown kind can carry a plain string."""
    library: str
    """The library ID."""
    version: str | None
    """The ref of the version the job is for; ``None`` for a job of the whole library."""
    state: JobState
    """Where the job is in its life."""
    commit_sha: str | None = None
    """The commit ``version`` was pinned to when the job was queued."""
    ref_kind: RefKind | None = None
    """What ``version`` is, as resolved when the job was queued."""
    done: int = 0
    """How much of ``total`` is done."""
    total: int = 0
    """The job's size; 0 until it is known."""
    problems: tuple[FileProblem, ...] = ()
    """The files skipped or imported with a note."""
    notes: int = 0
    """How many of ``problems`` are notes on imported files (derived, not stored)."""
    chunked: int = 0
    """Articles an import cut into chunks."""
    reused: int = 0
    """Articles whose chunks an earlier import had stored; for ``embed``, chunks found embedded."""
    parsed: int = 0
    """Articles an import parsed."""
    taken: int = 0
    """Articles an import took as an earlier import had stored them."""
    error: str | None = None
    """Why the job failed, for users; ``None`` unless it failed."""
    error_code: str | None = None
    """The stable code of ``error``: a ``SyncErrorCode``, an error's own code or ``unexpected``."""
    origin: VersionOrigin = VersionOrigin.MANUAL
    """``auto`` when the instance queued it on its own (the scheduled check, a repository's
    webhook, the embedding of what an import stored), else ``manual``; the first import of a
    version gives the version this origin."""
    created_by: Person | None = None
    """The person whose request queued it; ``None`` for the instance's own work, the command
    line, and jobs queued before #512."""
    created_at: datetime
    """When the job was queued."""
    started_at: datetime | None = None
    """When the job last started running."""
    finished_at: datetime | None = None
    """When the job ended."""
    cancelled_by: str | None = None
    """Who asked to cancel it (their user name); ``None`` unless someone did."""
    cancelled_at: datetime | None = None
    """When someone asked to cancel it; a running job stops at its next step boundary."""

    @property
    def cancel_requested(self) -> bool:
        """Whether someone asked to cancel the job (it may still be running until its next step)."""
        return self.cancelled_at is not None

    @property
    def finished(self) -> bool:
        """Whether the job has ended: ``succeeded``, ``failed`` or ``cancelled``."""
        return self.state not in {JobState.QUEUED, JobState.RUNNING}

    @classmethod
    def queued(
        cls,
        *,
        job_id: JobId,
        kind: JobKind,
        library: str,
        version: str | None,
        now: datetime,
        commit_sha: str | None = None,
        ref_kind: RefKind | None = None,
        origin: VersionOrigin = VersionOrigin.MANUAL,
        created_by: Person | None = None,
    ) -> Self:
        """Create a job that waits for the worker.

        Args:
            job_id: The new job's ID.
            kind: What the job does.
            library: The library ID.
            version: The version's ref; ``None`` for a job of the whole library.
            now: The time it is queued.
            commit_sha: The commit ``version`` is pinned to.
            ref_kind: What ``version`` is.
            origin: Whether the instance queued it on its own (``auto``) or not.
            created_by: The person whose request queued it, if any.

        Returns:
            The queued job.
        """
        return cls(
            id=job_id,
            kind=kind,
            library=library,
            version=version,
            commit_sha=commit_sha,
            ref_kind=ref_kind,
            origin=origin,
            created_by=created_by,
            state=JobState.QUEUED,
            created_at=now,
        )

    def started(self, now: datetime) -> Self:
        """Mark the job as picked up by the worker.

        Args:
            now: The time it starts.

        Returns:
            The running job.
        """
        return replace(self, state=JobState.RUNNING, started_at=now)

    def progressed(self, *, done: int, total: int) -> Self:
        """``done`` of ``total`` files processed so far.

        Args:
            done: How much is done.
            total: How much there is.

        Returns:
            The job with that progress.

        Raises:
            InvalidProgressError: ``done`` is negative or more than ``total``.
        """
        if not 0 <= done <= total:
            raise InvalidProgressError(done, total)
        return replace(self, done=done, total=total)

    def chunking(self, *, chunked: int, reused: int) -> Self:
        """Record how many articles were chunked now and how many reused stored chunks.

        Args:
            chunked: Articles cut into chunks.
            reused: Articles whose stored chunks were reused.

        Returns:
            The job with those counts.
        """
        return replace(self, chunked=chunked, reused=reused)

    def parsing(self, *, parsed: int, taken: int) -> Self:
        """Record how many articles were parsed now and how many taken as stored before.

        Args:
            parsed: Articles parsed.
            taken: Articles taken as stored.

        Returns:
            The job with those counts.
        """
        return replace(self, parsed=parsed, taken=taken)

    def with_problem(self, path: str, code: ProblemCode, reason: str) -> Self:
        """Record a problem with a file; the job goes on.

        Skips are kept up to ``MAX_JOB_PROBLEMS``, then counted in one ``truncated`` marker.
        Notes on imported articles (``front_matter``, ``markup``) have a separate, lower
        ``MAX_JOB_NOTES`` and are dropped beyond it, so they can never crowd skips out.

        Args:
            path: The file's repository path.
            code: What kind of problem it is.
            reason: What happened, in words for users.

        Returns:
            The job with the problem recorded, counted or dropped.
        """
        if code.is_article_note:
            if self.notes >= MAX_JOB_NOTES:
                return self
            problem = FileProblem(path=path, code=code, reason=reason)
            return replace(self, problems=(*self.problems, problem), notes=self.notes + 1)
        skip = FileProblem(path=path, code=code, reason=reason)
        return replace(self, problems=capped(self.problems, skip, notes=self.notes))

    @property
    def skipped_count(self) -> int:
        """Files left out of the version, including the ones past the cap."""
        return skipped(self.problems)

    def succeeded(self, now: datetime) -> Self:
        """Mark the job as finished.

        Args:
            now: The time it ended.

        Returns:
            The succeeded job.
        """
        return replace(self, state=JobState.SUCCEEDED, finished_at=now)

    def failed(self, error: str, now: datetime, *, code: str | None = None) -> Self:
        """Mark the job as stopped with ``error`` (the text) and its stable ``code``.

        Args:
            error: Why it failed, for users.
            now: The time it ended.
            code: The stable code of ``error``.

        Returns:
            The failed job.
        """
        return replace(self, state=JobState.FAILED, error=error, error_code=code, finished_at=now)

    def cancelling(self, by: str | None, now: datetime) -> Self:
        """Ask to cancel the job: a queued one is cancelled at once, a running one is flagged.

        Asking again while a running job is being cancelled changes nothing.

        Args:
            by: Who asks (their user name); ``None`` for the instance itself.
            now: The time of the request.

        Returns:
            The job, ``cancelled`` if it was queued, else flagged with who and when.

        Raises:
            JobFinishedError: The job has ended already.
        """
        if self.finished:
            raise JobFinishedError(self.id, self.state)
        if self.cancel_requested:
            return self
        flagged = replace(self, cancelled_by=by, cancelled_at=now)
        return flagged.cancelled(now) if self.state is JobState.QUEUED else flagged

    def cancelled(self, now: datetime) -> Self:
        """Mark the job as stopped because someone cancelled it.

        Args:
            now: The time it ended.

        Returns:
            The cancelled job; what it did so far is kept.
        """
        return replace(self, state=JobState.CANCELLED, finished_at=now)

    def requeued(self) -> Self:
        """Run again from the beginning, as if never started.

        Returns:
            The job queued again, its progress, problems and error cleared.
        """
        return replace(
            self,
            state=JobState.QUEUED,
            done=0,
            total=0,
            problems=(),
            chunked=0,
            reused=0,
            parsed=0,
            taken=0,
            notes=0,
            error=None,
            error_code=None,
            started_at=None,
            finished_at=None,
        )
