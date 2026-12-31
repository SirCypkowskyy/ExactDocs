"""``SqliteJobOverview``: jobs searched, counted and summed up over every library."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, literal_column, select, tuple_

from exactdocs.ingestion.adapters.driven._jobs import filtered, utc_text
from exactdocs.ingestion.adapters.driven.sqlite._jobs._reads import SqliteJobReads
from exactdocs.ingestion.adapters.driven.sqlite._jobs._rows import read_job
from exactdocs.ingestion.adapters.driven.sqlite._tables import jobs
from exactdocs.ingestion.constants._jobs import ABOVE_EVERY_JOB_ID
from exactdocs.ingestion.kinds import IMPORT_KINDS, JobState
from exactdocs.ingestion.models import Job, JobDayCount, JobFilter
from exactdocs_kernel import Sort, SortValue


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteJobOverview(SqliteJobReads):
    """Reads across libraries: the job search, its counts, the latest jobs and the statistics."""

    async def search(
        self,
        job_filter: JobFilter,
        *,
        sort: Sort,
        after: tuple[SortValue, str] | None,
        limit: int,
        offset: int = 0,
    ) -> Sequence[Job]:
        """Return up to ``limit`` of the jobs that pass the filter, in ``sort`` order.

        A keyset query: ``(sort value, id)`` compares as a row, in the sort's direction. Text
        columns compare by code point on both databases (PostgreSQL's are collated ``C`` by the
        migration), as Python compares str. A page of one library's jobs by ID keeps the range
        scan of ``list_page_for_library`` (the library bounds the row comparison on both ends).
        An offset is the database's ``OFFSET`` over the same order.

        Args:
            job_filter: Which jobs.
            sort: The order.
            after: The sort value and ID of the last job of the previous page.
            limit: At most this many jobs.
            offset: How many of the jobs in order (after ``after``) to skip first.

        Returns:
            The jobs in order, with their problems.
        """
        column = jobs.c[sort.field]
        query = filtered(jobs, job_filter)
        order: tuple[Any, ...] = (
            (column.desc(), jobs.c.id.desc()) if sort.descending else (column, jobs.c.id)
        )
        libraries = job_filter.libraries
        if sort.field == "id" and libraries is not None and len(libraries) == 1:
            (library,) = libraries
            if sort.descending:
                bound = ABOVE_EVERY_JOB_ID if after is None else after[1]
                query = query.where(
                    jobs.c.library >= library,
                    tuple_(jobs.c.library, jobs.c.id) < tuple_(library, bound),
                )
                order = (jobs.c.library.desc(), jobs.c.id.desc())
            else:
                bound = "" if after is None else after[1]
                query = query.where(
                    jobs.c.library <= library,
                    tuple_(jobs.c.library, jobs.c.id) > tuple_(library, bound),
                )
                order = (jobs.c.library, jobs.c.id)
        elif after is not None:
            row, bound = tuple_(column, jobs.c.id), tuple_(*after)
            query = query.where(row < bound if sort.descending else row > bound)
        query = query.order_by(*order).limit(limit)
        if offset:
            query = query.offset(offset)
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]

    async def count(self, job_filter: JobFilter) -> int:
        """Count the jobs that pass the filter.

        Args:
            job_filter: Which jobs.

        Returns:
            How many there are.
        """
        query = select(func.count()).select_from(filtered(jobs, job_filter).subquery())
        async with self.engine.connect() as connection:
            return (await connection.execute(query)).scalar_one()

    async def list_latest(self) -> Sequence[Job]:
        """Return the newest ``import`` or ``refresh`` job of every (library, version).

        Any other kind is left out before the newest is chosen: a later ``embed`` or ``push`` says
        nothing about how the version's last sync fared.

        Returns:
            One job per pair, ordered by library and version; the jobs without a version count as
            one pair per library.
        """
        # One grouped query (job IDs are time-ordered, so max(id) is the newest); NULL versions
        # group together.
        newest = (
            select(func.max(jobs.c.id))
            .where(jobs.c.kind.in_(sorted(IMPORT_KINDS)))
            .group_by(jobs.c.library, jobs.c.version)
        )
        query = (
            select(jobs)
            .where(jobs.c.id.in_(newest))
            .order_by(jobs.c.library, func.coalesce(jobs.c.version, ""))
        )
        async with self.engine.connect() as connection:
            return [read_job(row) for row in self._reported.keep(await connection.execute(query))]

    async def sync_states(self) -> Mapping[str, JobState]:
        """Return the state of every library's newest ``import`` or ``refresh`` job, in one query.

        Job IDs are time-ordered, so the greatest ID of a library's imports is its latest sync;
        only those rows' states are read.

        Returns:
            The state by library, as spelled in the jobs.
        """
        newest = (
            select(func.max(jobs.c.id))
            .where(jobs.c.kind.in_(sorted(IMPORT_KINDS)))
            .group_by(jobs.c.library)
        )
        query = select(jobs.c.library, jobs.c.state).where(jobs.c.id.in_(newest))
        async with self.engine.connect() as connection:
            rows = await connection.execute(query)
            return {row.library: JobState(row.state) for row in rows}

    async def daily_counts(self, *, start: datetime, end: datetime) -> Sequence[JobDayCount]:
        """Count the jobs queued in ``[start, end)`` by UTC day, state and kind, in one query.

        ``created_at`` is stored as UTC ISO-8601 text, so its first ten characters are the UTC
        day and the range is a text range of the ``ingestion_jobs_created_at`` index.

        Args:
            start: The first moment counted.
            end: The first moment no longer counted.

        Returns:
            One count per (day, state, kind) that has jobs.
        """
        # Literal positions: PostgreSQL groups by the expression only if it is spelled the same.
        day = func.substr(jobs.c.created_at, literal_column("1"), literal_column("10"))
        query = (
            select(day.label("day"), jobs.c.state, jobs.c.kind, func.count().label("jobs"))
            .where(jobs.c.created_at >= utc_text(start), jobs.c.created_at < utc_text(end))
            .group_by(day, jobs.c.state, jobs.c.kind)
        )
        async with self.engine.connect() as connection:
            rows = await connection.execute(query)
            return [
                JobDayCount(
                    day=date.fromisoformat(row.day),
                    state=JobState(row.state),
                    kind=row.kind,
                    count=row.jobs,
                )
                for row in rows
            ]
