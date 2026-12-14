"""Retrieval resolves a ref to the version it searches, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetActiveManifestQuery, GetLibraryQuery
from exactdocs.catalog.ports.driving import GetActiveManifest, GetLibrary
from exactdocs.retrieval.models import SearchableVersion, SourceHost
from exactdocs_kernel import NotFoundError, ValidationError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogSearchableVersions:
    """Implements ``retrieval.ports.driven.SearchableVersions`` using the catalog."""

    get_library: GetLibrary
    """The catalog's library read, for the repository and its rules."""
    get_active_manifest: GetActiveManifest
    """The catalog's resolution of a ref to the manifest it serves."""

    async def find(self, library: str, ref: str | None) -> SearchableVersion | None:
        """Resolve the exact ref (the default version without one) and name its active manifest.

        The manifest answer carries the commit, so the ref, the manifest and the commit come
        from one catalog call and cannot disagree.

        Args:
            library: The library ID.
            ref: The exact ref, or ``None`` for the default version.

        Returns:
            The version and its active manifest; ``None`` when the library or the exact ref is
            unknown, or the version serves no manifest.
        """
        try:
            active = await self.get_active_manifest(
                GetActiveManifestQuery(library=library, ref=ref)
            )
            if ref is not None and active.ref != ref:  # a short SHA does not count
                return None
            detail = await self.get_library(GetLibraryQuery(id=active.library))
        except NotFoundError, ValidationError:  # e.g. a ref git would not accept
            return None
        if active.manifest_id is None:
            return None
        return SearchableVersion(
            library=active.library,
            version=active.ref,
            manifest_id=active.manifest_id,
            commit_sha=active.commit_sha,
            repository_url=detail.source_url,
            host=SourceHost(detail.host.value),
            rules=tuple(detail.rules),
        )
