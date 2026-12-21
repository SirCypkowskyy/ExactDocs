"""The jobs a sync records itself: a no-op when a failed version is fine again, and failures."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import ImportedRef, Job, JobId, JobState
from exactdocs.ingestion.ports.driven import JobRepository
from exactdocs.ingestion.use_cases._libraries._sync._stamp import Stamp
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class SyncRecords:
    """The jobs a sync records itself, without queueing them: no-ops and failures."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""

    async def confirm(
        self, library: str, current: ImportedRef, tip: str, last: Job | None, stamp: Stamp
    ) -> str | None:
        """Record a succeeded no-op job when the version last failed: its error is over.

        Args:
            library: The library ID.
            current: The version.
            tip: The commit its ref names, the one it serves.
            last: The version's newest job, if any.
            stamp: Who the job is queued by.

        Returns:
            The no-op job's ID, or ``None`` when the version did not last fail.
        """
        if last is None or last.state is not JobState.FAILED:
            return None
        now = self.clock.now()
        noop = self._job(library, current, now, stamp, commit_sha=tip).started(now).succeeded(now)
        await self.jobs.add(noop)
        return noop.id

    async def failed(
        self,
        library: str,
        current: ImportedRef,
        reason: str,
        code: str,
        last: Job | None,
        stamp: Stamp,
    ) -> Job:
        """Record a failed job, unless the version's newest job already says the same.

        Args:
            library: The library ID.
            current: The version.
            reason: Why it failed, for users.
            code: The stable code.
            last: The version's newest job, if any.
            stamp: Who the job is queued by.

        Returns:
            The failed job, new or the newest one.
        """
        if (
            last is not None
            and last.state is JobState.FAILED
            and (last.error, last.error_code) == (reason, code)
        ):
            return last
        now = self.clock.now()
        job = self._job(library, current, now, stamp).failed(reason, now, code=code)
        await self.jobs.add(job)
        return job

    def _job(
        self,
        library: str,
        current: ImportedRef,
        now: datetime,
        stamp: Stamp,
        *,
        commit_sha: str | None = None,
    ) -> Job:
        """Make a ``refresh`` job of the version, not yet stored.

        Args:
            library: The library ID.
            current: The version.
            now: The time it is queued.
            stamp: Who it is queued by.
            commit_sha: The commit it is pinned to, if any.

        Returns:
            The queued job.
        """
        return Job.queued(
            job_id=JobId(str(uuid.uuid7())),
            kind=JobKind.REFRESH,
            library=library,
            version=current.ref,
            commit_sha=commit_sha,
            ref_kind=current.kind,
            now=now,
            origin=stamp.origin,
            created_by=stamp.created_by,
        )
