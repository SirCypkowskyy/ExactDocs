"""Ingestion asks whether a library ID exists, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery
from exactdocs.catalog.ports.driving import GetLibrary
from exactdocs.ingestion.models import ProposedId
from exactdocs_kernel import ForbiddenError, NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibraryIds:
    """Implements ``ingestion.ports.driven.LibraryIds`` using the catalog."""

    get_library: GetLibrary
    """The catalog's library read; a miss means the ID is free."""

    async def is_taken(self, library_id: ProposedId) -> bool:
        """Tell whether a library with this ID is in the catalog.

        Args:
            library_id: The proposed ID.

        Returns:
            ``True`` when the catalog has it.
        """
        try:
            await self.get_library(GetLibraryQuery(id=library_id))
        except NotFoundError:
            return False
        except ForbiddenError:  # there, but the caller may not read it: still taken
            return True
        return True
