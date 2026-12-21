"""Pin the version a library serves by default, or unpin it."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import LibraryDetail, PinDefaultVersionCommand
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.models import Access, LibraryId, VersionRef
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class PinDefaultVersionUseCase:
    """Implements ``ports.driving.PinDefaultVersion``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: PinDefaultVersionCommand) -> LibraryDetail:
        """Pin the version the ref names (stored by its exact ref), or unpin without a ref.

        Args:
            command: The library and the ref to pin; no ref unpins.

        Returns:
            The library as it is now.

        Raises:
            LibraryNotFoundError: The library is not in the catalog, or was removed meanwhile.
            VersionNotFoundError: The ref names no imported version, or it was removed meanwhile.
        """
        await require(self.access, command.library, Access.ADMINISTER)
        library_id = LibraryId(command.library)
        library = await self.repository.get(library_id)
        if library is None:
            raise LibraryNotFoundError(command.library)
        ref = None
        if command.ref is not None:
            version = library.find_version(VersionRef(command.ref))
            if version is None:
                raise VersionNotFoundError(str(library.id), command.ref)
            ref = version.ref
        if not await self.repository.pin_default(library.id, ref):  # removed in between
            if ref is None or await self.repository.get(library.id) is None:
                raise LibraryNotFoundError(command.library)
            raise VersionNotFoundError(str(library.id), command.ref)
        updated = await self.repository.get(library.id)
        if updated is None:  # deleted in between
            raise LibraryNotFoundError(command.library)
        return LibraryDetail.from_model(updated)
