"""Queue the collection of what a removal left behind."""

import logging

from exactdocs.ingestion.dtos import EnqueueJobCommand
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import Removed
from exactdocs.ingestion.ports.driven import JobRepository
from exactdocs.ingestion.ports.driving import EnqueueJob

log = logging.getLogger(__name__)


async def queue_collection(
    jobs: JobRepository, enqueue_job: EnqueueJob, removed: Removed
) -> str | None:
    """Queue the job that frees the content; the removal itself is done, so never raise.

    A collection already waiting for the library will see this removal too: reuse it.

    Args:
        jobs: Where jobs are stored.
        enqueue_job: Queues the collection.
        removed: What the catalog removed.

    Returns:
        The collection job's ID; ``None`` when it could not be queued.
    """
    try:
        for job in await jobs.list_unfinished_for_library(removed.library):
            if job.kind == JobKind.COLLECT and job.state is JobState.QUEUED:
                return job.id
        job = await enqueue_job(EnqueueJobCommand(kind=JobKind.COLLECT, library=removed.library))
    except Exception:
        log.exception("could not queue the collection after removing %s", removed.library)
        return None
    return job.id
