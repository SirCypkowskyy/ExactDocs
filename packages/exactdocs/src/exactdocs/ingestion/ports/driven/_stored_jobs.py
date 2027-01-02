"""The reads of the job repository, and what a running job reports to it."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import (
    Job,
    JobDayCount,
    JobFilter,
    JobId,
    ProblemCode,
)
from exactdocs_kernel import Sort, SortValue


class StoredJobs(Protocol):
    """Reads of stored jobs, the base of ``JobRepository``."""

    async def get(self, job_id: JobId) -> Job | None:
        """Return the job, or ``None``.

        Args:
            job_id: The job's ID.

        Returns:
            The job with its problems, or ``None`` when no job has this ID.
        """
        ...

    async def list_for_library(self, library: str) -> Sequence[Job]:
        """Return the library's jobs, newest first (job IDs are time-ordered).

        Args:
            library: The library ID.

        Returns:
            Every job of the library, with its problems.
        """
        ...

    async def list_unfinished_for_library(self, library: str) -> Sequence[Job]:
        """Return the library's ``queued`` and ``running`` jobs, newest first.

        Reads only those jobs, however many finished ones the library has: telling whether a
        ref is busy, and reusing a job that still waits, need nothing else.

        Args:
            library: The library ID.

        Returns:
            The library's unfinished jobs, with their problems, highest ID first.
        """
        ...

    async def list_newest_of_kind(self, library: str, kind: JobKind) -> Sequence[Job]:
        """Return the newest job of ``kind`` of each version of the library, without the others.

        Args:
            library: The library ID.
            kind: The job kind.

        Returns:
            One job per version (the newest), in no particular order.
        """
        ...

    async def list_page_for_library(
        self, library: str, *, before: str | None, limit: int
    ) -> Sequence[Job]:
        """Return one page of the library's jobs, newest first, without loading the others.

        Args:
            library: The library whose jobs are listed.
            before: Only jobs whose ID sorts before this one (the last job of the previous
                page, compared by code point); ``None`` starts at the newest job.
            limit: At most this many jobs.

        Returns:
            Up to ``limit`` jobs, with their problems, highest ID first.
        """
        ...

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

        A keyset page: ``(sort value, job ID)`` after ``after``, in the sort's direction; the ID
        breaks ties. ``sort.field`` is ``id``, ``created_at``, ``state``, ``kind`` or ``library``.

        Args:
            job_filter: Which jobs.
            sort: The order.
            after: The sort value and ID of the last job of the previous page; ``None`` starts.
            limit: At most this many jobs.
            offset: How many of the jobs in order (after ``after``) to skip first.

        Returns:
            The jobs in order, with their problems.
        """
        ...

    async def count(self, job_filter: JobFilter) -> int:
        """Count the jobs that pass the filter.

        Args:
            job_filter: Which jobs.

        Returns:
            How many there are.
        """
        ...

    async def libraries(self) -> Sequence[str]:
        """Return every library that has a job, as spelled in the jobs.

        Returns:
            The distinct library IDs, in no particular order.
        """
        ...

    async def list_latest(self) -> Sequence[Job]:
        """Return the newest ``import`` or ``refresh`` job of every (library, version).

        Any other kind is left out before the newest is chosen: a later ``embed`` or ``push`` says
        nothing about how the version's last sync fared.

        Returns:
            One job per pair, ordered by library and version; the jobs without a version count as
            one pair per library.
        """
        ...

    async def sync_states(self) -> Mapping[str, JobState]:
        """Return the state of every library's newest ``import`` or ``refresh`` job, in one query.

        Returns:
            The state by library, as spelled in the jobs; a library without such a job is left out.
        """
        ...

    async def daily_counts(self, *, start: datetime, end: datetime) -> Sequence[JobDayCount]:
        """Count the jobs queued in ``[start, end)`` by UTC day, current state and kind, at once.

        Args:
            start: The first moment counted (UTC midnight of the first day).
            end: The first moment no longer counted (UTC midnight after the last day).

        Returns:
            One count per (day, state, kind) that has jobs, in no particular order.
        """
        ...

    async def list_running(self) -> Sequence[Job]:
        """Return every job in the ``running`` state, a kind this release does not know included.

        Returns:
            The running jobs. Unknown kinds are plain ``str`` despite the ``JobKind`` annotation.
        """
        ...

    async def list_queued(self) -> Sequence[Job]:
        """Return every job in the ``queued`` state, oldest first.

        Returns:
            The queued jobs.
        """
        ...


class JobProgress(Protocol):
    """What a running job reports to; stored soon (not at every call), and at the job's end."""

    async def report(self, *, done: int, total: int) -> None:
        """``done`` of ``total`` files processed.

        Args:
            done: Files processed so far.
            total: Files to process in all.
        """
        ...

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        """Record a problem with a file (skipped or imported with a note); the job goes on.

        Args:
            path: The file's repository path.
            code: What kind of problem it is.
            reason: What happened, in words for users.
        """
        ...

    async def chunking(self, *, chunked: int, reused: int) -> None:
        """``chunked`` articles were cut into chunks, ``reused`` took the chunks stored before.

        Args:
            chunked: Articles cut into chunks by this import.
            reused: Articles whose chunks were already stored under the same chunking.
        """
        ...

    async def parsing(self, *, parsed: int, taken: int) -> None:
        """Record how many articles were parsed and how many taken as an import stored them.

        Args:
            parsed: Articles parsed by this import.
            taken: Articles whose parsed text an earlier import stored, taken as they were.
        """
        ...
