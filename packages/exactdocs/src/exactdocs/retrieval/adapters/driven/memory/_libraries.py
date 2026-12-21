"""The catalog's libraries, as a fixed list (tests)."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.models import CatalogLibrary


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryLibraries:
    """Implements ``ports.driven.Libraries`` with a fixed list."""

    libraries: Sequence[CatalogLibrary] = ()
    """The libraries, with or without a default version."""

    async def all(self) -> Sequence[CatalogLibrary]:
        """Return the libraries that have a default version.

        Returns:
            The libraries that have a default version.
        """
        return [lib for lib in self.libraries if lib.default_version is not None]

    async def canonical_id(self, library: str) -> str | None:
        """Find the listed library that matches in any letter case.

        Args:
            library: The ID asked for.

        Returns:
            Its ID as listed, or ``None``.
        """
        wanted = library.casefold()
        return next((lib.id for lib in self.libraries if lib.id.casefold() == wanted), None)
