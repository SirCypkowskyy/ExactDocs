"""Ingestion's MCP tools read a library that exists, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery
from exactdocs.catalog.ports.driving import GetLibrary
from exactdocs.ingestion.adapters.driving.mcp import KnownLibrary
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogKnownLibrary:
    """Finds the library an ``add_docs`` call names, using the catalog."""

    get_library: GetLibrary
    """The catalog's library read, limited to what the caller may read."""

    async def find(self, library: str) -> KnownLibrary | None:
        """Read a library the caller may read, as ``add_docs`` needs it.

        Args:
            library: The library ID.

        Returns:
            The library, or ``None`` when there is none the caller may read.
        """
        try:
            found = await self.get_library(GetLibraryQuery(id=library))
        except NotFoundError:
            return None
        return KnownLibrary(
            id=found.id,
            source_url=found.source_url,
            versions={v.ref: v.commit_sha for v in found.versions},
            include_paths=tuple(found.settings.include_paths),
            exclude_paths=tuple(found.settings.exclude_paths),
            tag_rules=tuple((r.pattern, r.tag) for r in found.settings.tag_rules),
        )
