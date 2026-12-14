"""Ingestion collects the catalog's garbage."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import CollectGarbageCommand
from exactdocs.catalog.ports.driving import CollectGarbage
from exactdocs.ingestion.models import Collected


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogCollector:
    """Implements ``ingestion.ports.driven.Collector`` using the catalog."""

    collect_garbage: CollectGarbage
    """The catalog's garbage collection."""

    async def collect(self, *, grace_seconds: int) -> Collected:
        """Delete superseded manifests past the grace period and the texts nothing uses.

        Args:
            grace_seconds: How long a superseded manifest is kept.

        Returns:
            How many manifests, texts and images were deleted.
        """
        done = await self.collect_garbage(CollectGarbageCommand(grace_seconds=grace_seconds))
        return Collected(deleted=done.manifests + done.contents + done.images)
