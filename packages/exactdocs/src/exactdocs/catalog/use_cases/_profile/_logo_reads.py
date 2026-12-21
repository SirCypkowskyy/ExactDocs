"""Read a library's logo, or say the caller's copy is current."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLogoQuery, Logo
from exactdocs.catalog.errors import LibraryNotFoundError, LogoNotFoundError
from exactdocs.catalog.models import Access, LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryLogos, LibraryRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLogoUseCase:
    """Implements ``ports.driving.GetLogo``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    logos: LibraryLogos
    """Keeps each library's logo."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetLogoQuery) -> Logo:
        """Read the library's logo, or only say the caller's copy is current.

        Args:
            query: The library and the logo versions the caller holds.

        Returns:
            The logo, or ``unchanged`` without bytes when its version is one the caller holds.

        Raises:
            LibraryNotFoundError: The library is not in the catalog (or hidden from the caller).
            LogoNotFoundError: The library has no logo.
        """
        await require(self.access, query.library, Access.READ)
        library_id = LibraryId(query.library)
        logo = await self.logos.get(library_id)
        if logo is None:
            if await self.repository.get(library_id) is None:
                raise LibraryNotFoundError(query.library)
            raise LogoNotFoundError(str(library_id))
        if logo.digest in query.known_digests:
            return Logo(
                digest=logo.digest, content_type=logo.content_type, data=b"", unchanged=True
            )
        return Logo(digest=logo.digest, content_type=logo.content_type, data=logo.data)
