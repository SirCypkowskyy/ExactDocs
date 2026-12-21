"""Embed one version's chunks."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial

from exactdocs.ingestion.constants import EMBED_ATTEMPTS, EMBED_RETRY_SECONDS
from exactdocs.ingestion.errors import EmbeddingUnavailableError
from exactdocs.ingestion.models import EmbeddedBatch, EmbedPlan, Job
from exactdocs.ingestion.ports.driven import Checkpoints, JobProgress, VersionEmbedder
from exactdocs.ingestion.use_cases._embedding._queue import EmbeddingQueue
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbedVersionUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.EMBED``: embeds one version (RET-01).

    Durable steps: the plan, then one per batch of chunks, then the switch of spaces. A job that
    resumes after a crash continues at its first unfinished batch; a batch done twice stores the
    same vectors again (keyed by chunk). A plan that created the space of a new model queues the
    other versions' jobs too, so every version is embedded again and no search mixes models.
    """

    embedder: VersionEmbedder
    """Retrieval: plans, embeds a batch, switches spaces."""
    queue: EmbeddingQueue
    """Queues the other versions when the model changed."""
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
    """Makes each step durable; without it an interrupted job starts over."""
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    """Waits between tries of a batch the model did not answer for now (tests: no wait)."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Embed the job's version, batch by batch.

        Args:
            job: The ``embed`` job (its library and version).
            progress: Where it reports: ``done`` of ``total`` chunks.
        """
        if job.version is None:
            return
        steps, library, ref = self.checkpoints, job.library, job.version
        plan: EmbedPlan = await steps.step(
            "plan the embedding", partial(self.embedder.plan, library, ref)
        )
        if plan.space_id is None:
            return
        if plan.created:
            await steps.step(
                "queue the other versions",
                partial(self.queue, None, besides=(library, ref), retry_cancelled=True),
            )
        await progress.report(done=0, total=plan.missing)
        embedded, reused, number = 0, 0, 0
        while True:
            number += 1
            batch: EmbeddedBatch = await steps.step(
                f"embed batch {number}", partial(self._batch, library, ref, plan)
            )
            embedded += batch.embedded
            done = embedded + reused
            if batch.left is not None:
                # What the job did not embed and is not left was embedded by a job sharing
                # chunks with it: done all the same, and counted as reused (#431).
                done = max(embedded, plan.missing - batch.left)
                if done - embedded > reused:
                    reused = done - embedded
                    await progress.chunking(chunked=0, reused=reused)
            await progress.report(done=done, total=max(done, plan.missing))
            if batch.finished:
                break
        await steps.step("switch embedding spaces", partial(self.embedder.finish, plan))

    async def _batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
        """Embed one batch, trying again with a growing wait while the model is unavailable.

        Inside the batch's step, so a try that succeeds is what the step records.

        Args:
            library: The library ID.
            ref: The version.
            plan: The job's plan.

        Returns:
            What the batch embedded. After ``EMBED_ATTEMPTS`` tries the last
            ``EmbeddingUnavailableError`` fails the job; the next start or import queues the
            version again.
        """
        for attempt in range(EMBED_ATTEMPTS - 1):
            try:
                return await self.embedder.embed_batch(library, ref, plan)
            except EmbeddingUnavailableError:
                await self.sleep(EMBED_RETRY_SECONDS * 2**attempt)
        return await self.embedder.embed_batch(library, ref, plan)
