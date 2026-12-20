"""Rebuild the full-text index in the current format."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import RebuiltIndexOut
from exactdocs.retrieval.ports.driven import SearchIndexMaintenance


@dataclass(frozen=True, slots=True, kw_only=True)
class RebuildSearchIndexUseCase:
    """Implements ``ports.driving.RebuildSearchIndex``."""

    maintenance: SearchIndexMaintenance
    """Rebuilds the index."""

    async def __call__(self) -> RebuiltIndexOut:
        """Build the new index beside the old one, then swap it in.

        Returns:
            The format the index is now in and how many chunks it holds.
        """
        return RebuiltIndexOut.from_model(await self.maintenance.rebuild())
