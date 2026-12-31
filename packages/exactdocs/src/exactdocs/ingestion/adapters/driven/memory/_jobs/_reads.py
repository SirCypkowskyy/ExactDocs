"""``InMemoryJobReads``: the reads of the job repository."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from exactdocs.ingestion.adapters.driven._jobs import RunnableJobs, matching
from exactdocs.ingestion.kinds import IMPORT_KINDS, JobKind, JobState
from exactdocs.ingestion.models import Job, JobDayCount, JobFilter, JobId
from exactdocs_kernel import Sort, SortValue, is_after


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryJobReads:
    """Reads the stored jobs. For tests."""

    jobs: dict[JobId, Job] = field(default_factory=dict)
    """The stored jobs, by ID."""
    _reported: RunnableJobs = field(default_factory=RunnableJobs, init=False, compare=False)
    """Tracks unknown job IDs already reported by this store."""

    async def get(self, job_id: JobId) -> Job | None:
        """Return the job, or ``None``.

        Args:
            job_id: The job's ID.

        Returns:
            The job, or ``None``.
        """
        return self._reported.known(self.jobs.get(job_id))

    async def list_for_library(self, library: str) -> Sequence[Job]:
        """Return the library's jobs, newest first (job IDs are time-ordered).

        Args:
            library: The library ID.

        Returns:
            Every job of the library.
        """
        mine = [job for job in self.jobs.values() if job.library == library]
        return sorted(self._reported.keep(mine), key=lambda job: job.id, reverse=True)

    async def list_newest_of_kind(self, library: str, kind: JobKind) -> Sequence[Job]:
        """Return the newest job of ``kind`` of each version of the library.

        Args:
            library: The library ID.
            kind: The job kind.

        Returns:
            One job per version.
        """
        newest: dict[str | None, Job] = {}
        for job in self.jobs.values():
            if job.library == library and job.kind == kind:
                known = newest.get(job.version)
                if known is None or job.id > known.id:
                    newest[job.version] = job
        return list(newest.values())

    async def list_unfinished_for_library(self, library: str) -> Sequence[Job]:
        """Return the library's ``queued`` and ``running`` jobs, newest first.

        Args:
            library: The library ID.

        Returns:
            The library's unfinished jobs, highest ID first.
        """
        mine = [job for job in self.jobs.values() if job.library == library and not job.finished]
        return sorted(self._reported.keep(mine), key=lambda job: job.id, reverse=True)

    async def list_page_for_library(
        self, library: str, *, before: str | None, limit: int
    ) -> Sequence[Job]:
        """Return up to ``limit`` of the library's jobs with an ID below ``before``, newest first.

        Args:
            library: The library whose jobs are listed.
            before: Only jobs whose ID sorts before this one; ``None`` starts at the newest.
            limit: At most this many jobs.

        Returns:
            The page, highest ID first.
        """
        mine = [
            job
            for job in self.jobs.values()
            if job.library == library and (before is None or job.id < before)
        ]
        return self._reported.keep(sorted(mine, key=lambda job: job.id, reverse=True)[:limit])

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

        Args:
            job_filter: Which jobs.
            sort: The order.
            after: The sort value and ID of the last job of the previous page.
            limit: At most this many jobs.
            offset: How many of the jobs in order (after ``after``) to skip first.

        Returns:
            The jobs in order.
        """

        def value(job: Job) -> SortValue:
            """Return the job's value of the sort field.

            Args:
                job: The job.

            Returns:
                The ID, the stored form of the creation time, the state, the kind or the library.
            """
            return {
                "id": job.id,
                "created_at": job.created_at.isoformat(timespec="microseconds"),
                "state": job.state.value,
                "kind": job.kind,
                "library": job.library,
            }[sort.field]

        ordered = sorted(
            matching(self._reported.keep(self.jobs.values()), job_filter),
            key=lambda j: (value(j), j.id),
            reverse=sort.descending,
        )
        if after is not None:
            ordered = [j for j in ordered if is_after((value(j), j.id), after, sort=sort)]
        return ordered[offset : offset + limit]

    async def count(self, job_filter: JobFilter) -> int:
        """Count the jobs that pass the filter.

        Args:
            job_filter: Which jobs.

        Returns:
            How many there are.
        """
        return len(matching(self._reported.keep(self.jobs.values()), job_filter))

    async def libraries(self) -> Sequence[str]:
        """Return every library that has a job, as spelled in the jobs.

        Returns:
            The distinct library IDs.
        """
        return sorted({job.library for job in self.jobs.values()})

    async def list_latest(self) -> Sequence[Job]:
        """Return the newest ``import`` or ``refresh`` job of every (library, version).

        Any other kind is left out before the newest is chosen: a later ``embed`` or ``push`` says
        nothing about how the version's last sync fared.

        Returns:
            One job per pair, ordered by library and version; the jobs without a version count as
            one pair per library.
        """
        newest: dict[tuple[str, str | None], Job] = {}
        for job in sorted(self.jobs.values(), key=lambda job: job.id):
            if job.kind in IMPORT_KINDS:
                newest[job.library, job.version] = job
        return sorted(
            self._reported.keep(newest.values()), key=lambda job: (job.library, job.version or "")
        )

    async def sync_states(self) -> Mapping[str, JobState]:
        """Return the state of every library's newest ``import`` or ``refresh`` job.

        Returns:
            The state by library, as spelled in the jobs.
        """
        newest: dict[str, Job] = {}
        for job in sorted(self.jobs.values(), key=lambda job: job.id):
            if job.kind in IMPORT_KINDS:
                newest[job.library] = job
        return {library: job.state for library, job in newest.items()}

    async def daily_counts(self, *, start: datetime, end: datetime) -> Sequence[JobDayCount]:
        """Count the jobs queued in ``[start, end)`` by UTC day, state and kind.

        Args:
            start: The first moment counted.
            end: The first moment no longer counted.

        Returns:
            One count per (day, state, kind) that has jobs.
        """
        counts: Counter[tuple[date, JobState, str]] = Counter(
            (job.created_at.astimezone(UTC).date(), job.state, job.kind)
            for job in self.jobs.values()
            if start <= job.created_at < end
        )
        return [
            JobDayCount(day=day, state=state, kind=kind, count=count)
            for (day, state, kind), count in counts.items()
        ]

    async def list_running(self) -> Sequence[Job]:
        """Return every job in the ``running`` state, a kind this release does not know included.

        Returns:
            The running jobs.
        """
        return [job for job in self.jobs.values() if job.state is JobState.RUNNING]

    async def list_queued(self) -> Sequence[Job]:
        """Return every job in the ``queued`` state, oldest first.

        Returns:
            The queued jobs.
        """
        waiting = [job for job in self.jobs.values() if job.state is JobState.QUEUED]
        return sorted(self._reported.keep(waiting), key=lambda job: (job.created_at, job.id))
