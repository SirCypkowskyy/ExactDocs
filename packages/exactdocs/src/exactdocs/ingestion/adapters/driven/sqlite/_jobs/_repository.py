"""``SqliteJobRepository``: storing, claiming, cancelling and deleting jobs."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import case, delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from exactdocs.ingestion.adapters.driven.sqlite._jobs._overview import SqliteJobOverview
from exactdocs.ingestion.adapters.driven.sqlite._jobs._rows import job_values, read_job
from exactdocs.ingestion.adapters.driven.sqlite._rows import stored_moment
from exactdocs.ingestion.adapters.driven.sqlite._tables import jobs
from exactdocs.ingestion.constants._jobs import ACTIVE_JOB_STATES
from exactdocs.ingestion.errors import PushQueuedError, VersionImportingError
from exactdocs.ingestion.kinds import IMPORT_KINDS, JobKind, JobState
from exactdocs.ingestion.models import Job, JobId


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteJobRepository(SqliteJobOverview):
    """Implements ``ports.driven.JobRepository`` with SQLAlchemy Core on SQLite."""

    async def add(self, job: Job) -> None:
        """Store a new job; the unique index refuses a second unfinished import of a ref.

        Args:
            job: The new job.

        Raises:
            VersionImportingError: ``job`` is an unfinished import of a ref that has one.
            PushQueuedError: ``job`` is a queued push of a ref that has one queued.
            IntegrityError: Another constraint refused the row (a job ID that exists).
        """
        try:
            async with self.engine.begin() as connection:
                await connection.execute(insert(jobs).values(**job_values(job)))
        except IntegrityError as error:
            if job.kind in IMPORT_KINDS and job.state in ACTIVE_JOB_STATES and job.version:
                raise VersionImportingError(job.library, job.version) from error
            if (job.kind, job.state) == (JobKind.PUSH, "queued") and job.version and job.ref_kind:
                raise PushQueuedError(job.library, job.version, job.ref_kind) from error
            raise

    async def save(self, job: Job) -> None:
        """Replace the stored job that has the same ID, unless it is ``cancelled``.

        The cancellation columns are not written: a running job's progress never wipes out a
        cancellation stored meanwhile (only ``cancel`` writes them).

        Args:
            job: The job as it is now.
        """
        values = {
            k: v for k, v in job_values(job).items() if k not in {"cancelled_by", "cancelled_at"}
        }
        saved = (
            update(jobs)
            .where(jobs.c.id == job.id, jobs.c.state != JobState.CANCELLED)
            .values(**values)
        )
        async with self.engine.begin() as connection:
            await connection.execute(saved)

    async def cancel(self, job_id: JobId, *, by: str | None, now: datetime) -> Job | None:
        """Ask to cancel a queued or running job in one UPDATE; a finished one is left alone.

        The statement decides the race with the worker: a queued job becomes ``cancelled`` (its
        ``CASE`` reads the row as it was), a running one is only flagged; a job that ended, that
        was asked already or of a kind this release does not know matches nothing.

        Args:
            job_id: The job's ID.
            by: Who cancels it.
            now: The time of the request.

        Returns:
            The job after the request, or ``None`` when no row has this ID.
        """
        queued = jobs.c.state == JobState.QUEUED
        asked = (
            update(jobs)
            .where(
                jobs.c.id == job_id,
                jobs.c.state.in_([JobState.QUEUED, JobState.RUNNING]),
                jobs.c.cancelled_at.is_(None) & jobs.c.kind.in_(tuple(JobKind)),
            )
            .values(
                state=case((queued, JobState.CANCELLED.value), else_=jobs.c.state),
                finished_at=case((queued, stored_moment(now)), else_=jobs.c.finished_at),
                cancelled_by=by,
                cancelled_at=stored_moment(now),
            )
        )
        async with self.engine.begin() as connection:
            await connection.execute(asked)
            row = (await connection.execute(select(jobs).where(jobs.c.id == job_id))).first()
        return read_job(found) if (found := self._reported.known(row)) is not None else None

    async def delete_for(self, library: str, version: str | None = None) -> None:
        """Delete the library's jobs (only those of ``version`` when given), never a running one.

        Args:
            library: The library ID.
            version: Only the jobs of this ref; ``None`` deletes every job of the library.
        """
        doomed = delete(jobs).where(jobs.c.library == library, jobs.c.state != JobState.RUNNING)
        if version is not None:
            doomed = doomed.where(jobs.c.version == version)
        async with self.engine.begin() as connection:
            await connection.execute(doomed)

    async def claim_next(self, now: datetime) -> Job | None:
        """Atomically start the oldest queued job whose library has no running job.

        One UPDATE ... RETURNING statement, so SQLite's single writer decides the race, also
        between processes sharing the database. An idle poll only reads: it never takes the
        write lock that migrations and progress saves wait for.

        Args:
            now: The time recorded as the job's ``started_at``.

        Returns:
            The started job, or ``None`` when no queued job may start.
        """
        known = jobs.c.kind.in_(tuple(JobKind))  # a newer release's kind stays for it to run
        async with self.engine.connect() as connection:
            waiting = select(jobs.c.id).where(jobs.c.state == JobState.QUEUED, known).limit(1)
            if (await connection.execute(waiting)).first() is None:
                return None
        busy = select(jobs.c.library).where(jobs.c.state == JobState.RUNNING)
        oldest = (
            select(jobs.c.id)
            .where(jobs.c.state == JobState.QUEUED, jobs.c.library.not_in(busy), known)
            .order_by(jobs.c.created_at, jobs.c.id)
            .limit(1)
            .scalar_subquery()
        )
        claim = (
            update(jobs)
            .where(jobs.c.id == oldest)
            .values(state=JobState.RUNNING, started_at=stored_moment(now))
            .returning(*jobs.c)
        )
        async with self.engine.begin() as connection:
            row = (await connection.execute(claim)).first()
        return read_job(row) if row and row.kind in JobKind else None
