"""Delete superseded manifests past their grace period, then contents nobody uses."""

from dataclasses import dataclass
from datetime import timedelta

from exactdocs.catalog.dtos import CollectGarbageCommand, CollectionResult
from exactdocs.catalog.ports.driven import ManifestRepository
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectGarbageUseCase:
    """Implements ``ports.driving.CollectGarbage``."""

    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    clock: Clock
    """Tells the time that stamps what is stored and when the grace periods end."""

    async def __call__(self, command: CollectGarbageCommand) -> CollectionResult:
        """Delete manifests superseded before the grace period, then contents nobody uses.

        Args:
            command: The grace period.

        Returns:
            How many manifests, texts and images were deleted.
        """
        cutoff = self.clock.now() - timedelta(seconds=command.grace_seconds)
        collected = await self.manifests.collect_garbage(superseded_before=cutoff)
        return CollectionResult.from_model(collected)
