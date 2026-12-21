"""Re-tag every version of a library."""

import logging
from dataclasses import dataclass, field
from functools import partial

from exactdocs.ingestion.errors import ReprocessFailedError
from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    ChunkIndex,
    ImportedTagStore,
    JobProgress,
    LibraryLocks,
    LibrarySources,
)
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome
from exactdocs.ingestion.use_cases._reprocessing._versions import library_versions

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetagLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.RETAG``: nothing is fetched or chunked.

    Each version's stored articles get the imported tags the library's tag rules give them now
    (with their stored front matter), in one catalog transaction per version, then their chunks
    the same tags: the catalog switches at once, search follows right after. Under the library's
    tag lock, like manual tagging, so the two never interleave. Every article's tags are sent
    to both every time (each side writes only what differs), so a rerun after a crash or a
    failure between the two writes brings the chunks in line. A version that fails keeps what
    it had and the others go on; the job then fails with every failure.

    Durable steps (``checkpoints``): the list of versions, then one per version, so a resumed
    job does not re-tag the versions it had finished. A version killed halfway is re-tagged
    again, which is safe for the reason above.
    """

    sources: LibrarySources
    """Where a library's tag rules and versions are read."""
    tags: ImportedTagStore
    """The imported tags of what each version serves."""
    index: ChunkIndex
    """Where the chunks' tags are refreshed."""
    tag_locks: LibraryLocks
    """The library's tag lock, shared with manual tagging."""
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
    """Makes the job's steps durable."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Re-tag every version; raising fails the job.

        Args:
            job: The ``retag`` job.
            progress: Where the job reports, counting versions.

        Raises:
            ReprocessFailedError: Some versions could not be re-tagged.
        """
        step = self.checkpoints.step
        versions = await step(
            "list the versions", partial(library_versions, self.sources, job.library)
        )
        await progress.report(done=0, total=len(versions))
        reused = 0
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            outcome = await step(
                f"re-tag {current.ref}", partial(self._one, job.library, current.ref)
            )
            reused += outcome.reused
            if outcome.failure is not None:
                failures.append((current.ref, *outcome.failure))
            await progress.chunking(chunked=0, reused=reused)
            await progress.report(done=done, total=len(versions))
        if failures:
            raise ReprocessFailedError(failures)

    async def _one(self, library: str, ref: str) -> VersionOutcome:
        """Re-tag one version, inside its durable step; a failure is the outcome.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The version's outcome.
        """
        try:
            return VersionOutcome(reused=await self._retag(library, ref))
        except Exception as error:
            log.warning("re-tagging %s %s failed", library, ref, exc_info=True)
            return VersionOutcome(failure=(failure_code(error), describe_failure(error)))

    async def _retag(self, library: str, ref: str) -> int:
        """Re-tag one version with the rules as they are now; return its stored articles.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            How many articles the version has; 0 when it serves nothing.
        """
        rules = (await self.sources.get(library)).tag_rules
        async with self.tag_locks.of(library):
            stored = await self.tags.stored_tags(library, ref)
            if stored is None or not stored.articles:
                return 0
            wanted = {article.path: article.retagged(rules) for article in stored.articles}
            everything = await self.tags.set_imported_tags(stored.manifest_id, wanted)
            if everything:
                await self.index.retag(stored.manifest_id, everything)
            return len(stored.articles)
