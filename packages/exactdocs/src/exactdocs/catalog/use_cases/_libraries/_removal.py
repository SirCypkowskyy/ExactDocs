"""Delete a library with its versions and manifests."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import Removal, RemoveLibraryCommand
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import Access, LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveLibraryUseCase:
    """Implements ``ports.driving.RemoveLibrary``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: RemoveLibraryCommand) -> Removal:
        """Delete the library with its versions and manifests.

        Args:
            command: The library.

        Returns:
            Every manifest removed.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        await require(self.access, command.library, Access.OWN)
        library = await self.repository.get(LibraryId(command.library))
        if library is None:
            raise LibraryNotFoundError(command.library)
        removed = await self.manifests.remove_library(library.id)
        await self.access.forget(library.id.value)
        return Removal(
            library=str(library.id), ref=None, manifest_ids=list(removed), default_ref=None
        )
