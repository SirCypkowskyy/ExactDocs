"""Ingestion removes versions and libraries, through the catalog and retrieval."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import Removal as CatalogRemoval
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
        return self._removal(
            await self.version_remover(RemoveVersionCommand(library=library, ref=ref))
        )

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
        return self._removal(removed)

    @staticmethod
    def _removal(result: CatalogRemoval) -> Removed:
        """Translate the catalog's removal into ingestion's.

        Args:
            result: What the catalog removed.

        Returns:
            The same, in ingestion's terms.
        """
        return Removed(
            library=result.library,
            ref=result.ref,
            manifest_ids=tuple(result.manifest_ids),
            default_ref=result.default_ref,
        )
