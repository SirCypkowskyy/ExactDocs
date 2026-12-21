"""Queue embedding after a job that stored chunks."""

import logging
from dataclasses import dataclass

from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import JobHandler, JobProgress
from exactdocs.ingestion.use_cases._embedding._queue import EmbeddingQueue

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbedAfterJob:
    """Implements ``ports.driven.JobHandler`` around a job that stores chunks: embeds them next.

    When the job succeeds, the library's versions that are not fully embedded get ``embed``
    jobs; they run after it (one job per library at a time). Failing to queue them never fails
    the job: the next start queues what is still missing.
    """

    inner: JobHandler
    """The job that stores chunks (an import, a re-processing)."""
    queue: EmbeddingQueue
    """Queues the ``embed`` jobs."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Run the job, then queue the embedding of what it stored.

        Args:
            job: The job.
            progress: Where it reports.
        """
        await self.inner(job, progress)
        try:
            # What it stored is new: a version whose embedding was cancelled is queued again.
            await self.queue(job.library, retry_cancelled=True)
        except Exception:
            log.exception("could not queue the embedding of %s after job %s", job.library, job.id)
