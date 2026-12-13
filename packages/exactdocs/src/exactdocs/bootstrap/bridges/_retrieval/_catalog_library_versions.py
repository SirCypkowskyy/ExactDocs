"""Retrieval lists a library's versions, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery
from exactdocs.catalog.ports.driving import GetLibrary
from exactdocs.retrieval.models import KnownVersions
from exactdocs_kernel import NotFoundError, ValidationError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibraryVersions:
    """Implements ``retrieval.ports.driven.LibraryVersions`` using the catalog (#605)."""

    get_library: GetLibrary
    """The catalog's library read: every version with its import time, and the default."""

    async def of(self, library: str) -> KnownVersions | None:
        """List the library's imported refs, the most recently imported first, and its default.

        Args:
            library: The library ID.

        Returns:
            The versions; ``None`` when the catalog has no such library or hides it.
        """
        try:
            detail = await self.get_library(GetLibraryQuery(id=library))
        except NotFoundError, ValidationError:
            return None
        by_ref = sorted(detail.versions, key=lambda v: v.ref)
        newest = sorted(by_ref, key=lambda v: v.imported_at, reverse=True)
        return KnownVersions(versions=tuple(v.ref for v in newest), default=detail.default_version)
