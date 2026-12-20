"""The full-text index's format, and whether a rebuild would change it."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import SearchIndexStateOut
from exactdocs.retrieval.ports.driven import SearchIndexMaintenance


@dataclass(frozen=True, slots=True, kw_only=True)
class GetSearchIndexStateUseCase:
    """Implements ``ports.driving.GetSearchIndexState``."""

    maintenance: SearchIndexMaintenance
    """Reads the index's format."""

    async def __call__(self) -> SearchIndexStateOut:
        """Report the stored format against the current one.

        Returns:
            The stored and current formats, and the engine.
        """
        return SearchIndexStateOut.from_model(await self.maintenance.state())
