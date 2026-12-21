"""The recovery hook of an interrupted import: it drops what the import left pending."""

from dataclasses import dataclass

from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import ChunkIndex, VersionPublisher
from exactdocs.ingestion.use_cases._shielded import discard_pending


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscardInterruptedImportUseCase:
    """Implements ``ports.driven.RecoveryHook`` for ``JobKind.IMPORT``."""

    versions: VersionPublisher
    """Discards the pending manifests."""
    index: ChunkIndex
    """Discards the pending chunks."""

    async def __call__(self, job: Job, /) -> None:
        """Drop what the interrupted run stored; a library has one running import at a time.

        Args:
            job: The interrupted import.
        """
        await discard_pending(self.versions, self.index, job.library, None)
