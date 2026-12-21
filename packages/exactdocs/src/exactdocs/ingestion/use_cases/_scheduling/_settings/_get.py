"""Read a library's scheduled check."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import AutoSyncOut, GetAutoSyncQuery
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import AccessPolicy, AutoSyncStore, LibrarySources
from exactdocs.ingestion.use_cases._access import require_role


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAutoSyncUseCase:
    """Implements ``ports.driving.GetAutoSync``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    schedules: AutoSyncStore
    """Where schedules are kept."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetAutoSyncQuery) -> AutoSyncOut:
        """Return the library's schedule; ``enabled`` false when it has none.

        Args:
            query: The library.

        Returns:
            The schedule.
        """
        await require_role(self.access, query.library, Access.READ)
        library = query.library.lower()
        await self.sources.get(library)  # an unknown library is not found
        found = await self.schedules.get(library)
        return AutoSyncOut.disabled(library) if found is None else AutoSyncOut.from_model(found)
