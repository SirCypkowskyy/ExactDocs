"""``InMemoryImportedTags``: the imported tags of entries, rewritten."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from exactdocs.catalog.adapters.driven.memory._manifests import InMemoryManifestRepository
from exactdocs.catalog.models import ImportedTags, ManifestId


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryImportedTags:
    """Implements ``ports.driven.ImportedTagWriter`` on an ``InMemoryManifestRepository``."""

    repository: InMemoryManifestRepository
    """The manifests."""

    async def set_imported_tags(
        self, manifest_id: ManifestId, tags: Mapping[str, ImportedTags]
    ) -> Mapping[str, tuple[str, ...]]:
        """Replace the imported tags and their sources of the named entries; report every one.

        Args:
            manifest_id: The manifest.
            tags: The new imported tags with their sources, by path.

        Returns:
            The tags of each given entry the manifest has, by path.
        """
        found = self.repository.manifests.get(manifest_id)
        if found is None:
            return {}
        entries = tuple(
            replace(e, tags=tags[e.path].tags, sources=tags[e.path].sources)
            if e.path in tags
            else e
            for e in found.entries
        )
        self.repository.manifests[manifest_id] = replace(found, entries=entries)
        return {e.path: e.all_tags for e in entries if e.path in tags}
