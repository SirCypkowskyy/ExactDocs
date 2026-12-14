"""Retrieval names every library's default version, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.ports.driving import ListDefaultManifests
from exactdocs.retrieval.models import SearchableVersion, SourceHost


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogDefaultVersions:
    """Implements ``retrieval.ports.driven.DefaultVersions`` using the catalog."""

    list_default_manifests: ListDefaultManifests
    """The catalog's list of every library's default version and its manifest."""

    async def all(self) -> Sequence[SearchableVersion]:
        """Name every library's default version with an active manifest, in one catalog call.

        Returns:
            The default versions.
        """
        found = await self.list_default_manifests()
        return [
            SearchableVersion(
                library=m.library,
                version=m.ref,
                manifest_id=m.manifest_id,
                commit_sha=m.commit_sha,
                repository_url=m.source_url,
                host=SourceHost(m.host.value),
            )
            for m in found.manifests
        ]
