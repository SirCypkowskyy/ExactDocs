"""Remove a library that has no versions."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import DiscardLibraryCommand
from exactdocs.catalog.errors import LibraryNotEmptyError
from exactdocs.catalog.models import LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscardLibraryUseCase:
    """Implements ``ports.driving.DiscardLibrary``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: DiscardLibraryCommand) -> None:
        """Remove the library if it exists and has no versions.

        Args:
            command: The library.

        Raises:
            LibraryNotEmptyError: The library has imported versions.
        """
        library = await self.repository.get(LibraryId(command.id))
        if library is None:
            return
        if library.versions:
            raise LibraryNotEmptyError(str(library.id))
        await self.repository.delete(library.id)
        await self.access.forget(library.id.value)
