"""Ingestion collects unreferenced chunks, through retrieval."""

from dataclasses import dataclass

from exactdocs.ingestion.models import Collected
from exactdocs.retrieval.dtos import CollectChunksCommand
from exactdocs.retrieval.ports.driving import CollectChunks


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalCollector:
    """Implements ``ingestion.ports.driven.Collector`` using retrieval."""

    collect_chunks: CollectChunks
    """Retrieval's garbage collection of chunk rows."""

    async def collect(self, *, grace_seconds: int) -> Collected:
        """Delete chunk rows of manifests the catalog no longer knows, and unused chunk sets.

        The job's grace period keeps superseded *catalog* manifests; the catalog is already
        done with them, so retrieval asks for none beyond its own five minutes of doubt about
        a manifest the catalog has not answered for yet. That also sweeps the rows of a removal
        whose ``RemoveChunks`` failed.

        Args:
            grace_seconds: The job's grace period (not used, see above).

        Returns:
            How many manifests' rows and chunk sets were deleted.
        """
        del grace_seconds
        done = await self.collect_chunks(CollectChunksCommand(grace_seconds=0))
        return Collected(deleted=done.manifests + done.chunk_sets)
