"""Collect what removals left behind."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.constants import DEFAULT_GRACE_SECONDS
from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import Collector, JobProgress

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectGarbageUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.COLLECT``.

    Runs each domain's collector in order (the catalog first: retrieval keeps what the catalog
    still knows), then fails the job if any collector failed, after the others had their turn.
    Chunk IDs of collected manifests are not kept as tombstones yet: a stale ID older than the
    grace period answers ``not_found`` instead of ``stale_chunk`` (see docs/plan/e7-mcp.md, E7-03).
    """

    collectors: Sequence[Collector]
    """Each domain's collector, in order."""
    grace_seconds: int = DEFAULT_GRACE_SECONDS
    """How long something stays after it became unused."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Collect; raising fails the job.

        Args:
            job: The ``collect`` job.
            progress: Where the job reports, counting collectors.
        """
        errors: list[Exception] = []
        await progress.report(done=0, total=len(self.collectors))
        for done, collector in enumerate(self.collectors, 1):
            try:
                await collector.collect(grace_seconds=self.grace_seconds)
            except Exception as error:
                log.exception("collection for %s failed", job.library)
                errors.append(error)
            await progress.report(done=done, total=len(self.collectors))
        if errors:
            raise errors[0]
