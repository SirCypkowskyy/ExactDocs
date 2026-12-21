"""Follow the default version's logo."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ApplyLogoCommand
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import LibraryId, LibraryLogo, VersionRef
from exactdocs.catalog.ports.driven import LibraryLogos, LibraryRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplyLogoUseCase:
    """Implements ``ports.driving.ApplyLogo``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    logos: LibraryLogos
    """Keeps each library's logo."""

    async def __call__(self, command: ApplyLogoCommand) -> None:
        """Follow the default version's logo: keep it, or remove the library's when it has none.

        The logo of any other version is ignored, as its README is (``ApplyReadme``), so a
        library shows the logo of the version its ID resolves to, and the newest import of an old
        tag never replaces it. The same bytes are not written again (a branch synced often).
        The caller does not retry: if this fails the library keeps its logo until the default
        version is imported again.

        Args:
            command: The version imported and its logo, if any.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        library = await self.repository.get(LibraryId(command.library))
        if library is None:
            raise LibraryNotFoundError(command.library)
        default = library.default_version()
        if default is None or default.ref != VersionRef(command.ref):
            return
        if command.logo is None:
            if library.logo is not None:
                await self.logos.remove(library.id)
            return
        logo = LibraryLogo(
            content_type=command.logo.content_type,
            data=command.logo.data,
            path=command.logo.path,
            ref=default.ref,
        )
        if logo.digest != library.logo:
            await self.logos.put(library.id, logo)
