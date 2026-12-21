"""Running a started job's handler: the cancellation check between steps and how the job ended."""

import logging
from collections.abc import Mapping
from contextvars import ContextVar

from exactdocs.ingestion.errors import JobCancelledError
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import JobHandler, JobProgress, JobRepository
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code
from exactdocs.ingestion.use_cases._jobs._execution._cancel_check import CancelCheck
from exactdocs.ingestion.use_cases._jobs._execution._ended import Ended
from exactdocs.ingestion.use_cases._jobs._execution._progress import Progress
from exactdocs_kernel import Clock

log = logging.getLogger(__name__)


async def stop_if_cancelled() -> None:
    """Raise ``JobCancelledError`` when the job running in this task was cancelled."""
    check = _running_job.get()
    if check is not None:
        await check()


# The cancellation check of the job running in this task (set by ``run_started``): the steps of its
# handler call it before each step, however deep they are built. ``None`` outside a job.
_running_job: ContextVar[CancelCheck | None] = ContextVar("exactdocs_running_job", default=None)


async def run_started(
    jobs: JobRepository, clock: Clock, handlers: Mapping[JobKind, JobHandler], job: Job
) -> None:
    """Run a started job's handler and store how it ended (raising only if that store fails).

    The handler's steps stop it, between two of them, once someone cancelled the job: it is
    then stored ``cancelled``, with what it had done. A handler that ended before its next step
    boundary ends as it would have (the cancellation came too late).

    Args:
        jobs: Where jobs are stored.
        clock: Tells the time.
        handlers: What runs each job kind.
        job: The started job.
    """
    progress = Progress(jobs=jobs, job=job)
    handler = handlers.get(job.kind)
    running = _running_job.set(CancelCheck(jobs=jobs, job_id=job.id))
    try:
        ended = await _attempt(handler, job, progress)
    finally:
        _running_job.reset(running)
    now = clock.now()
    if ended is None:
        final = progress.job.cancelled(now)
    elif ended.failure is None:
        final = progress.job.succeeded(now)
    else:
        final = progress.job.failed(ended.failure, now, code=ended.code)
    try:
        await jobs.save(final)
    except Exception:
        log.exception("could not store the end of job %s (%s)", job.id, job.kind)
        raise


async def _attempt(handler: JobHandler | None, job: Job, progress: JobProgress) -> Ended | None:
    """Run the handler; return how it ended, or ``None`` when it stopped because it was cancelled.

    Args:
        handler: What runs the job's kind; ``None`` when none is registered.
        job: The started job.
        progress: Where it reports.

    Returns:
        How it ended; ``None`` for a job that stopped at a step boundary, cancelled.
    """
    if handler is None:
        return Ended(failure=f"no handler is registered for job kind {str(job.kind)!r}")
    try:
        await stop_if_cancelled()  # cancelled while it was being started
        await handler(job, progress)
    except JobCancelledError:
        log.info("job %s (%s) stopped: it was cancelled", job.id, job.kind)
        return None
    except Exception as error:
        log.exception("job %s (%s) failed", job.id, job.kind)
        return Ended(failure=describe_failure(error), code=failure_code(error))
    return Ended()
