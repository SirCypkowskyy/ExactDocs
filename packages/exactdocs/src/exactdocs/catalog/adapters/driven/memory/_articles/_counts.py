"""``InMemoryArticleCounts``: how many articles each version has."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exactdocs.catalog.adapters.driven.memory._manifests import InMemoryManifestRepository
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import LibraryId, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryArticleCounts:
    """Implements ``ports.driven.ArticleCounts`` over the in-memory manifests. For tests."""

    manifests: InMemoryManifestRepository
    """The manifests whose entries are counted."""

    async def count_articles(
        self, versions: Sequence[tuple[LibraryId, VersionRef]]
    ) -> Mapping[tuple[LibraryId, VersionRef], int]:
        """Count the entries of these versions' active manifests, by (library, ref).

        Args:
            versions: The versions, as ``(library, ref)``.

        Returns:
            The number of entries of each version's active manifest.
        """
        active = {
            (m.library, m.ref): len(m.entries)
            for m in self.manifests.manifests.values()
            if m.state is ManifestState.ACTIVE
        }
        return {v: active[v] for v in versions if v in active}
