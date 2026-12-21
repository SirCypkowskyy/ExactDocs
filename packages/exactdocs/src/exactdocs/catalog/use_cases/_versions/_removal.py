"""Delete a version and its manifests."""

from dataclasses import dataclass, replace

from exactdocs.catalog.dtos import Removal, RemoveVersionCommand
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.models import Access, LibraryId, VersionRef
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveVersionUseCase:
    """Implements ``ports.driving.RemoveVersion``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: RemoveVersionCommand) -> Removal:
        """Delete the version and its manifests; report which version is the default now.

        Args:
            command: The library and the exact ref.

        Returns:
            The manifests removed and the default version now.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
            VersionNotFoundError: The library has no version of exactly this ref.
        """
        await require(self.access, command.library, Access.ADMINISTER)
        library_id, ref = LibraryId(command.library), VersionRef(command.ref)
        library = await self.repository.get(library_id)
        if library is None:
            raise LibraryNotFoundError(command.library)
        if all(v.ref != ref for v in library.versions):  # exact: a short SHA removes nothing
            raise VersionNotFoundError(str(library.id), str(ref))
        removed = await self.manifests.remove_version(library.id, ref)
        remaining = replace(
            library, versions=frozenset(v for v in library.versions if v.ref != ref)
        )
        default = remaining.default_version()
        return Removal(
            library=str(library.id),
            ref=str(ref),
            manifest_ids=list(removed),
            default_ref=None if default is None else str(default.ref),
        )
