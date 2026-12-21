"""Change a library's fields and remember that a user chose them."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import LibraryDetail, UpdateLibraryCommand
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import Access, LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class UpdateLibraryUseCase:
    """Implements ``ports.driving.UpdateLibrary``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: UpdateLibraryCommand) -> LibraryDetail:
        """Change the given fields and remember that a user chose them.

        Args:
            command: The library and the fields to change.

        Returns:
            The library as it is now.

        Raises:
            LibraryNotFoundError: The library is not in the catalog, or was removed meanwhile.
        """
        await require(self.access, command.id, Access.ADMINISTER)
        library = await self.repository.get(LibraryId(command.id))
        if library is None:
            raise LibraryNotFoundError(command.id)
        await self.repository.set_text(
            library.id, title=command.title, description=command.description
        )
        updated = await self.repository.get(library.id)
        if updated is None:  # deleted in between
            raise LibraryNotFoundError(command.id)
        return LibraryDetail.from_model(updated)
