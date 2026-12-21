"""``ScannedArticleCounts``: article counts read one version at a time (for tests)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exactdocs.catalog.models import LibraryId, TagSelection, VersionRef
from exactdocs.catalog.module._stand_ins._entries import ScannedEntries
from exactdocs.catalog.ports.driven import ManifestRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ScannedArticleCounts:
    """The default ``article_counts`` of ``build``: reads each version's entries (for tests)."""

    manifests: ManifestRepository
    """Where the entries are read from."""

    async def count_articles(
        self, versions: Sequence[tuple[LibraryId, VersionRef]]
    ) -> Mapping[tuple[LibraryId, VersionRef], int]:
        """Count the entries of these versions' active manifests, one version at a time.

        Args:
            versions: The versions, as ``(library, ref)``.

        Returns:
            The number of entries of each version's active manifest.
        """
        found: dict[tuple[LibraryId, VersionRef], int] = {}
        entries = ScannedEntries(manifests=self.manifests)
        for version, manifest in (await self.manifests.get_active_many(versions)).items():
            found[version] = await entries.count(
                manifest.id, prefix="", tags=TagSelection(), text=None
            )
        return found
