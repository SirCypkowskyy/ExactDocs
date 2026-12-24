"""``InMemoryLibraryLogos``: the logos kept beside the libraries."""

from dataclasses import dataclass

from exactdocs.catalog.adapters.driven.memory._libraries._repository import (
    InMemoryLibraryRepository,
)
from exactdocs.catalog.models import LibraryId, LibraryLogo


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryLibraryLogos:
    """Implements ``ports.driven.LibraryLogos`` over an ``InMemoryLibraryRepository``. For tests."""

    libraries: InMemoryLibraryRepository
    """The libraries; their ``logos`` hold what this store keeps."""

    async def get(self, library_id: LibraryId) -> LibraryLogo | None:
        """Return the library's logo.

        Args:
            library_id: The library.

        Returns:
            The logo, or ``None``.
        """
        return self.libraries.logos.get(library_id)

    async def put(self, library_id: LibraryId, logo: LibraryLogo) -> None:
        """Make ``logo`` the library's logo; nothing happens for an unknown library.

        Args:
            library_id: The library.
            logo: Its new logo.
        """
        if library_id in self.libraries.libraries:
            self.libraries.logos[library_id] = logo

    async def remove(self, library_id: LibraryId) -> None:
        """Forget the library's logo.

        Args:
            library_id: The library.
        """
        self.libraries.logos.pop(library_id, None)
