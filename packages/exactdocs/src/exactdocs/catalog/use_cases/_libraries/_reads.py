"""Fetch one library by ID."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery, LibraryDetail
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import Access, LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLibraryUseCase:
    """Implements ``ports.driving.GetLibrary``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetLibraryQuery) -> LibraryDetail:
        """Fetch one library by ID.

        Args:
            query: The library ID.

        Returns:
            The library with every version and its settings.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        await require(self.access, query.id, Access.READ)
        library = await self.repository.get(LibraryId(query.id))
        if library is None:
            raise LibraryNotFoundError(query.id)
        return LibraryDetail.from_model(library)
