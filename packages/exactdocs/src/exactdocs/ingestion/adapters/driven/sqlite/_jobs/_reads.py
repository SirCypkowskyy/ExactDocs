"""``SqliteJobReads``: one job, and the jobs of a library or a state."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven._jobs import RunnableJobs
from exactdocs.ingestion.adapters.driven.sqlite._jobs._rows import read_job
from exactdocs.ingestion.adapters.driven.sqlite._tables import jobs
from exactdocs.ingestion.constants._jobs import ABOVE_EVERY_JOB_ID, UNFINISHED_JOBS_SQL
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import Job, JobId


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteJobReads:
    """Reads jobs by ID, library and state."""

    engine: AsyncEngine
    """The database the jobs table lives in."""
    _reported: RunnableJobs = field(default_factory=RunnableJobs, init=False, compare=False)
    """Tracks unknown job IDs already reported by this store."""

    async def get(self, job_id: JobId) -> Job | None:
        """Return the job, or ``None``.

        Args:
            job_id: The job's ID.

        Returns:
            The job, or ``None`` when no row has this ID.
        """
        async with self.engine.connect() as connection:
            row = (await connection.execute(select(jobs).where(jobs.c.id == job_id))).first()
        return read_job(found) if (found := self._reported.known(row)) is not None else None

    async def list_for_library(self, library: str) -> Sequence[Job]:
        """Return the library's jobs, newest first (job IDs are time-ordered).

        Args:
            library: The library ID.

        Returns:
            Every job of the library.
        """
        query = select(jobs).where(jobs.c.library == library).order_by(jobs.c.id.desc())
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]

    async def list_newest_of_kind(self, library: str, kind: JobKind) -> Sequence[Job]:
        """Return the newest job of ``kind`` of each version of the library, in one query.

        Job IDs are time-ordered, so the greatest ID of each version is its newest job; only
        those rows are read in full.

        Args:
            library: The library ID.
            kind: The job kind.

        Returns:
            One job per version.
        """
        newest = (
            select(func.max(jobs.c.id))
            .where(jobs.c.library == library, jobs.c.kind == kind)
            .group_by(jobs.c.version)
        )
        query = select(jobs).where(jobs.c.id.in_(newest))
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]

    async def list_unfinished_for_library(self, library: str) -> Sequence[Job]:
        """Return the library's ``queued`` and ``running`` jobs, newest first.

        One SELECT that reads the partial index ``ingestion_jobs_unfinished`` (``library, id``
        over unfinished rows only), so the library's finished jobs and their problems are never
        read, and the rows come out in ID order without a sort.

        Args:
            library: The library ID.

        Returns:
            The library's unfinished jobs, highest ID first.
        """
        query = (
            select(jobs)
            .where(jobs.c.library == library, text(UNFINISHED_JOBS_SQL))
            .order_by(jobs.c.id.desc())
        )
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]

    async def list_page_for_library(
        self, library: str, *, before: str | None, limit: int
    ) -> Sequence[Job]:
        """Return up to ``limit`` of the library's jobs with an ID below ``before``, newest first.

        A keyset query that reads a range of the ``(library, id)`` index, so only the page's
        rows, problems included, are read. Text columns compare by code point on both databases
        (PostgreSQL's are collated ``C`` by the migration), as Python compares str.

        It is spelled ``library >= :l AND (library, id) < (:l, :before) ORDER BY library DESC,
        id DESC``, which selects the same rows as ``library = :l AND id < :before ORDER BY id
        DESC`` (#330). With ``library = :l`` PostgreSQL drops ``library`` from the sort order, so
        a backward walk of the primary key that filters on the library serves the order as well;
        for an old library behind many newer jobs of others it can look cheaper than the index
        and read every one of those jobs. Without the equality only ``(library, id)`` gives the
        order, and the row comparison bounds both ends of the range. The first page is bounded
        by ``ABOVE_EVERY_JOB_ID``, so it and later pages are one statement with one plan.

        Args:
            library: The library whose jobs are listed.
            before: Only jobs whose ID sorts before this one; ``None`` starts at the newest.
            limit: At most this many jobs.

        Returns:
            The page, highest ID first.
        """
        bound = ABOVE_EVERY_JOB_ID if before is None else before
        query = (
            select(jobs)
            .where(
                jobs.c.library >= library,
                tuple_(jobs.c.library, jobs.c.id) < tuple_(library, bound),
            )
            .order_by(jobs.c.library.desc(), jobs.c.id.desc())
            .limit(limit)
        )
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]

    async def libraries(self) -> Sequence[str]:
        """Return every library that has a job, as spelled in the jobs.

        Returns:
            The distinct library IDs.
        """
        async with self.engine.connect() as connection:
            return list((await connection.execute(select(jobs.c.library).distinct())).scalars())

    async def list_running(self) -> Sequence[Job]:
        """Return every job in the ``running`` state, a kind this release does not know included.

        Returns:
            The running jobs, by ID.
        """
        query = select(jobs).where(jobs.c.state == JobState.RUNNING).order_by(jobs.c.id)
        async with self.engine.connect() as connection:
            return [read_job(row) for row in await connection.execute(query)]

    async def list_queued(self) -> Sequence[Job]:
        """Return every job in the ``queued`` state, oldest first.

        Returns:
            The queued jobs.
        """
        query = (
            select(jobs)
            .where(jobs.c.state == JobState.QUEUED)
            .order_by(jobs.c.created_at, jobs.c.id)
        )
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]
