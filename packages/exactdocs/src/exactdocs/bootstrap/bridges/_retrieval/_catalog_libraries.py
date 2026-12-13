"""Retrieval lists and reads libraries, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery, ListLibrariesQuery
from exactdocs.catalog.ports.driving import GetLibrary, ListLibraries
from exactdocs.retrieval.models import CatalogLibrary
from exactdocs_kernel import MAX_LIMIT, NotFoundError, ValidationError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibraries:
    """Implements ``retrieval.ports.driven.Libraries`` using the catalog."""

    list_libraries: ListLibraries
    """The catalog's paged library list."""
    get_library: GetLibrary
    """Spells a library ID as the catalog stores it."""

    async def canonical_id(self, library: str) -> str | None:
        """Ask the catalog for the library.

        Args:
            library: The ID in any letter case.

        Returns:
            The ID as the catalog spells it, or ``None`` when it has no such library.
        """
        try:
            return (await self.get_library(GetLibraryQuery(id=library))).id
        except NotFoundError, ValidationError:
            return None

    async def all(self) -> Sequence[CatalogLibrary]:
        """Read every page of the catalog's list, skipping libraries with no default version.

        Returns:
            The libraries that have a default version.
        """
        found: list[CatalogLibrary] = []
        cursor = None
        while True:
            page = await self.list_libraries(ListLibrariesQuery(limit=MAX_LIMIT, cursor=cursor))
            found += [
                CatalogLibrary(
                    id=lib.id,
                    title=lib.title,
                    description=lib.description,
                    source_url=lib.source_url,
                    default_version=lib.default_version,
                    versions=tuple(r.ref for r in lib.refs),
                    version_count=lib.version_count,
                    last_imported_at=lib.last_imported_at,
                )
                for lib in page.libraries
                if lib.default_version is not None
            ]
            cursor = page.next_cursor
            if cursor is None:
                return found
