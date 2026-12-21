"""Run one job."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.ingestion.constants import ACTIVE_JOB_STATES
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import JobId, JobState
from exactdocs.ingestion.ports.driven import JobHandler, JobRepository, RecoveryHook
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code
from exactdocs.ingestion.use_cases._jobs._execution._steps import run_started
from exactdocs_kernel import Clock

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunJobUseCase:
    """Implements ``ports.driving.RunJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind."""
    hooks: Mapping[JobKind, RecoveryHook]
    """What cleans up after an interrupted job, by kind."""

    async def __call__(self, job_id: str, /) -> None:
        """Start (or resume) the job, run its handler and record how it ended.

        A job found ``running`` was interrupted: its kind's recovery hook undoes what the
        interrupted step left half done (a hook that raises fails the job), then the job starts
        over, its handler replaying the durable steps it had completed; one that someone had
        asked to cancel ends ``cancelled`` there instead. A ``cancelled`` job never starts.

        Args:
            job_id: The job's ID.
        """
        job = await self.jobs.get(JobId(job_id))
        if job is None or job.state not in ACTIVE_JOB_STATES:
            return
        if job.state is JobState.RUNNING:
            hook = self.hooks.get(job.kind)
            try:
                if hook is not None:
                    await hook(job)
            except Exception as error:
                log.exception("recovery of job %s (%s) failed", job.id, job.kind)
                failure = f"recovery failed: {describe_failure(error)}"
                await self.jobs.save(
                    job.failed(failure, self.clock.now(), code=failure_code(error))
                )
                return
            if job.cancel_requested:  # cancelled, then interrupted: it does not start again
                await self.jobs.save(job.cancelled(self.clock.now()))
                return
            job = job.requeued()  # its progress is rebuilt as the steps are replayed
        started = job.started(self.clock.now())
        await self.jobs.save(started)
        await run_started(self.jobs, self.clock, self.handlers, started)
