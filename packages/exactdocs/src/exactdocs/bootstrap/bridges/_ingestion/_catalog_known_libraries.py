"""Ingestion lists every library, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ListLibrariesQuery
from exactdocs.catalog.ports.driving import ListLibraries
from exactdocs.ingestion.models import KnownLibrary
from exactdocs_kernel import MAX_LIMIT


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogKnownLibraries:
    """Implements ``ingestion.ports.driven.KnownLibraries`` using the catalog."""

    list_libraries: ListLibraries
    """The catalog's paged library list."""

    async def all(self) -> list[KnownLibrary]:
        """Read every page of the catalog's list, libraries without versions too.

        Returns:
            Every library, its ID as the catalog spells it.
        """
        found: list[KnownLibrary] = []
        cursor = None
        while True:
            page = await self.list_libraries(ListLibrariesQuery(limit=MAX_LIMIT, cursor=cursor))
            found += [
                KnownLibrary(library_id=lib.id, source_url=lib.source_url) for lib in page.libraries
            ]
            cursor = page.next_cursor
            if cursor is None:
                return found
