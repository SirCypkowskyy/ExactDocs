"""The queue of versions waiting to be embedded."""

from dataclasses import dataclass

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job, JobState, VersionOrigin
from exactdocs.ingestion.ports.driven import JobRepository, JobRunner, VersionEmbedder
from exactdocs.ingestion.use_cases._jobs._ids import new_job_id
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingQueue:
    """Queues ``embed`` jobs for the versions the embedding model has not fully embedded.

    Only a *queued* job counts as one already: a running one may be embedding with a model
    that changed meanwhile, and stops without covering the version for the new one. A version
    whose newest ``embed`` job a person cancelled is left alone unless ``retry_cancelled``: the
    start and the nightly upkeep must not undo the cancellation, an import or a changed model
    (new chunks to embed, or a new space) queue it again.
    """

    jobs: JobRepository
    """Where jobs are stored."""
    runner: JobRunner
    """Told about each new job."""
    clock: Clock
    """Stamps new jobs."""
    embedder: VersionEmbedder
    """Names the versions not fully embedded."""

    async def __call__(
        self,
        library: str | None,
        *,
        besides: tuple[str, str] | None = None,
        retry_cancelled: bool = False,
    ) -> int:
        """Queue one ``embed`` job per version not fully embedded, unless one is queued already.

        Args:
            library: Only this library's versions; ``None``: every library's.
            besides: A (library, version) to leave out: the job that is embedding it.
            retry_cancelled: Also the versions whose newest ``embed`` job was cancelled.

        Returns:
            How many jobs were queued.
        """
        queued = 0
        waiting: dict[str, set[str | None]] = {}
        for version in await self.embedder.unembedded(library):
            if (version.library, version.ref) == besides:
                continue
            if version.library not in waiting:
                waiting[version.library] = await self._skipped(
                    version.library, retry_cancelled=retry_cancelled
                )
            if version.ref in waiting[version.library]:
                continue
            job = Job.queued(
                job_id=new_job_id(),
                kind=JobKind.EMBED,
                library=version.library,
                version=version.ref,
                now=self.clock.now(),
                origin=VersionOrigin.AUTO,  # the instance embeds on its own, nobody asks
            )
            await self.jobs.add(job)
            await self.runner.submit(job)
            waiting[version.library].add(version.ref)
            queued += 1
        return queued

    async def _skipped(self, library: str, *, retry_cancelled: bool) -> set[str | None]:
        """Return the library's versions not to queue: one waits, or a person cancelled it.

        Args:
            library: The library ID.
            retry_cancelled: Queue the cancelled ones again.

        Returns:
            Their refs.
        """
        skipped = {
            job.version
            for job in await self.jobs.list_unfinished_for_library(library)
            if job.kind == JobKind.EMBED and job.state is JobState.QUEUED
        }
        if not retry_cancelled:
            skipped |= {
                job.version
                for job in await self.jobs.list_newest_of_kind(library, JobKind.EMBED)
                if job.state is JobState.CANCELLED
            }
        return skipped
