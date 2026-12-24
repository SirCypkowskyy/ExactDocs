"""``InMemoryJobRepository``: storing, claiming, cancelling and deleting jobs."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Self

from exactdocs.ingestion.adapters.driven.memory._jobs._reads import InMemoryJobReads
from exactdocs.ingestion.errors import PushQueuedError, VersionImportingError
from exactdocs.ingestion.kinds import IMPORT_KINDS, JobKind, JobState
from exactdocs.ingestion.models import Job, JobId


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryJobRepository(InMemoryJobReads):
    """Implements ``ports.driven.JobRepository``. For tests."""

    @classmethod
    def of(cls, jobs: Iterable[Job]) -> Self:
        """Create a repository pre-filled with ``jobs``.

        Args:
            jobs: The jobs to store.

        Returns:
            The repository.
        """
        return cls(jobs={job.id: job for job in jobs})

    async def add(self, job: Job) -> None:
        """Store a new job; a second unfinished import, or queued push, of one ref is refused.

        Args:
            job: The new job.

        Raises:
            VersionImportingError: ``job`` is an unfinished import of a ref that has one.
            PushQueuedError: ``job`` is a queued push of a ref that has one queued.
        """
        if job.kind in IMPORT_KINDS and not job.finished and job.version:
            for other in self.jobs.values():
                same = (other.library, other.version) == (job.library, job.version)
                if same and other.kind in IMPORT_KINDS and not other.finished:
                    raise VersionImportingError(job.library, job.version or "")
        if (job.kind, job.state) == (JobKind.PUSH, "queued") and job.version and job.ref_kind:
            key = (job.library, job.version, job.ref_kind)
            for other in self.jobs.values():
                queued = other.kind == JobKind.PUSH and other.state is JobState.QUEUED
                if queued and (other.library, other.version, other.ref_kind) == key:
                    raise PushQueuedError(job.library, job.version, job.ref_kind)
        self.jobs[job.id] = job

    async def save(self, job: Job) -> None:
        """Replace the stored job that has the same ID, unless it is ``cancelled``.

        The stored cancellation (who, when) is kept: only ``cancel`` sets it.

        Args:
            job: The job as it is now.
        """
        stored = self.jobs.get(job.id)
        if stored is not None and stored.state is JobState.CANCELLED:
            return
        if stored is not None:
            job = replace(job, cancelled_by=stored.cancelled_by, cancelled_at=stored.cancelled_at)
        self.jobs[job.id] = job

    async def cancel(self, job_id: JobId, *, by: str | None, now: datetime) -> Job | None:
        """Ask to cancel a queued or running job, once; a finished one is left as it is.

        Args:
            job_id: The job's ID.
            by: Who cancels it.
            now: The time of the request.

        Returns:
            The job after the request, or ``None`` when there is none.
        """
        if (job := await self.get(job_id)) is None or job.finished or job.cancel_requested:
            return job
        self.jobs[job_id] = job.cancelling(by, now)
        return self.jobs[job_id]

    async def delete_for(self, library: str, version: str | None = None) -> None:
        """Delete the library's jobs (only those of ``version`` when given), never a running one.

        Args:
            library: The library ID.
            version: Only the jobs of this ref; ``None`` deletes every job of the library.
        """
        for job in list(self.jobs.values()):
            if (
                job.library == library
                and job.state is not JobState.RUNNING
                and (version is None or job.version == version)
            ):
                del self.jobs[job.id]

    async def claim_next(self, now: datetime) -> Job | None:
        """Atomically start the oldest queued job whose library has no running job.

        Args:
            now: The time recorded as the job's ``started_at``.

        Returns:
            The started job, or ``None`` when no queued job may start.
        """
        busy = {job.library for job in self.jobs.values() if job.state is JobState.RUNNING}
        waiting = [
            job
            for job in self.jobs.values()
            if job.state is JobState.QUEUED and job.kind in JobKind
        ]
        for job in sorted(waiting, key=lambda job: (job.created_at, job.id)):
            if job.library not in busy:
                started = job.started(now)
                self.jobs[job.id] = started
                return started
        return None
