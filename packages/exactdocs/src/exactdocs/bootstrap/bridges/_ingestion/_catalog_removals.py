"""Ingestion removes versions and libraries, through the catalog and retrieval."""

from dataclasses import dataclass

from exactdocs.bootstrap.bridges._ingestion._catalog_removed import removal
from exactdocs.catalog.dtos import RemoveLibraryCommand, RemoveVersionCommand
from exactdocs.catalog.ports.driving import RemoveLibrary, RemoveVersion
from exactdocs.ingestion.models import Removed
from exactdocs.retrieval.dtos import ForgetLibraryCommand
from exactdocs.retrieval.ports.driving import ForgetLibrary


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogRemovals:
    """Implements ``ingestion.ports.driven.Removals`` using the catalog (and retrieval)."""

    version_remover: RemoveVersion
    """The catalog's removal of a version."""
    library_remover: RemoveLibrary
    """The catalog's removal of a library."""
    forget_library: ForgetLibrary
    """Drops retrieval's per-library settings once the catalog has removed the library."""

    async def remove_version(self, library: str, ref: str) -> Removed:
        """Remove the version from the catalog.

        Args:
            library: The library ID.
            ref: The version.

        Returns:
            What the catalog removed.
        """
        return removal(await self.version_remover(RemoveVersionCommand(library=library, ref=ref)))

    async def remove_library(self, library: str) -> Removed:
        """Remove the library from the catalog, then retrieval's settings of it (its mode).

        Retrieval goes second: if it failed, the library would be gone and its leftover row
        harmless until the same ID is added again, never the other way round.

        Args:
            library: The library ID.

        Returns:
            What the catalog removed.
        """
        removed = await self.library_remover(RemoveLibraryCommand(library=library))
        await self.forget_library(ForgetLibraryCommand(library=removed.library))
        return removal(removed)
