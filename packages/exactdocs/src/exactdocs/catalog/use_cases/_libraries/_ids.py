"""Tell an authorized creator whether a library ID is taken."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery
from exactdocs.catalog.errors import LibraryCreationDeniedError
from exactdocs.catalog.models import LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class IsLibraryIdTakenUseCase:
    """Implements ``ports.driving.IsLibraryIdTaken`` for authorized creators."""

    repository: LibraryRepository
    """The catalog's libraries."""
    access: AccessPolicy
    """Instance creation permission."""

    async def __call__(self, query: GetLibraryQuery) -> bool:
        """Check an ID without granting the caller read access to its existing library.

        Args:
            query: The proposed ID.

        Returns:
            Whether the ID is occupied.

        Raises:
            LibraryCreationDeniedError: The caller lacks creation permission.
        """
        if not await self.access.can_create(query.id):
            raise LibraryCreationDeniedError
        return await self.repository.get(LibraryId(query.id)) is not None
