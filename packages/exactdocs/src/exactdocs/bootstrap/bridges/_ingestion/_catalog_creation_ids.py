"""Ingestion asks whether a proposed library ID is taken, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery
from exactdocs.catalog.ports.driving import IsLibraryIdTaken
from exactdocs.ingestion.models import ProposedId


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogCreationIds:
    """Implements ``ingestion.ports.driven.LibraryIds`` with the catalog's creation probe."""

    is_library_id_taken: IsLibraryIdTaken
    """Creation-authorized availability check independent of library read access."""

    async def is_taken(self, library_id: ProposedId) -> bool:
        """Tell whether an authorized creator's proposed library ID is occupied.

        Args:
            library_id: The proposed library ID.

        Returns:
            Whether the catalog has the ID.
        """
        return await self.is_library_id_taken(GetLibraryQuery(id=library_id))
