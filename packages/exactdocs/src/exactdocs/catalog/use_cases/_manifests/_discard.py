"""Delete a version's pending manifests."""

from dataclasses import dataclass
from datetime import timedelta

from exactdocs.catalog.dtos import DiscardedManifests, DiscardPendingManifestsCommand
from exactdocs.catalog.models import LibraryId, ManifestId
from exactdocs.catalog.ports.driven import ManifestRepository
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscardPendingManifestsUseCase:
    """Implements ``ports.driving.DiscardPendingManifests``."""

    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    clock: Clock
    """Tells the time that stamps what is stored and when the grace periods end."""

    async def __call__(self, command: DiscardPendingManifestsCommand) -> DiscardedManifests:
        """Delete the pending manifest(s); active and superseded ones are never touched.

        Args:
            command: The filters.

        Returns:
            How many pending manifests were deleted.
        """
        older = command.older_than_seconds
        count = await self.manifests.discard_pending(
            manifest_id=None if command.manifest_id is None else ManifestId(command.manifest_id),
            library_id=None if command.library is None else LibraryId(command.library),
            created_before=None if older is None else self.clock.now() - timedelta(seconds=older),
        )
        return DiscardedManifests(count=count)
