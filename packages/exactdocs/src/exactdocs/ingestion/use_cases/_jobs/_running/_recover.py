"""Recover the jobs an earlier process left unfinished."""

import logging
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass

from exactdocs.ingestion.constants import UNKNOWN_KIND_ERROR
from exactdocs.ingestion.errors import UnknownJobKindError
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.ports.driven import JobRepository, JobRunner, RecoveryHook
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code
from exactdocs.ingestion.use_cases._jobs._running._queued import submit_queued
from exactdocs_kernel import Clock

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoverJobsUseCase:
    """Implements ``ports.driving.RecoverJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    hooks: Mapping[JobKind, RecoveryHook]
    """What cleans up after an interrupted job, by kind."""
    runner: JobRunner
    """What runs queued jobs."""

    async def __call__(
        self, *, resuming: Callable[[], Awaitable[Collection[str]]] | None = None
    ) -> None:
        """Run the hook of every job left ``running``, then queue it again to run from scratch.

        A job someone had asked to cancel ends ``cancelled`` after its hook instead. A kind
        without a hook has nothing to clean up. A hook that raises fails its job instead
        of keeping the app from starting, because re-running over unclean state would be worse.
        A job ``resuming`` answers is the runner's to resume (from its last durable step) and is
        left alone. A job of a kind this release does not know, which a newer release left
        ``running``, fails with ``unknown_job_kind``. Every other queued job is then submitted to
        the runner, oldest first: also the ones queued while it was not running.

        Args:
            resuming: Tells the IDs of the jobs the runner has; ``None``: it has none.
        """
        # Safe with several processes on one database: a job runs inside its workflow, and the
        # runner lists every executor's live workflows in ``resuming``, so another process's
        # running job is never re-queued here. The runner is asked after the jobs are read, so
        # one that another process has just started is in its answer, unless it ended since.
        running = await self.jobs.list_running()
        live = await resuming() if resuming is not None else ()
        unfinished = {job.id for job in await self.jobs.list_running()}
        for job in running:
            if job.id in live or job.id not in unfinished:
                continue
            if job.kind not in JobKind:  # its release is gone; failing it frees its library's queue
                error = f"{UnknownJobKindError(job.kind)}: a newer release started it and is gone"
                await self.jobs.save(job.failed(error, self.clock.now(), code=UNKNOWN_KIND_ERROR))
                log.warning("failed job %s: %s", job.id, error)
                continue
            hook = self.hooks.get(job.kind)
            try:
                if hook is not None:
                    await hook(job)
            except Exception as error:
                log.exception("recovery of job %s (%s) failed", job.id, job.kind)
                await self.jobs.save(
                    job.failed(
                        f"recovery failed: {describe_failure(error)}",
                        self.clock.now(),
                        code=failure_code(error),
                    )
                )
            else:
                if job.cancel_requested:  # it was stopping when the process ended
                    await self.jobs.save(job.cancelled(self.clock.now()))
                else:
                    await self.jobs.save(job.requeued())
        await submit_queued(self.jobs, self.runner, live)
