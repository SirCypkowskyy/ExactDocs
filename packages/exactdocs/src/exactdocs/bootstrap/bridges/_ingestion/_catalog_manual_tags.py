"""Ingestion sets the tags a person gave an article, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.dtos import SetManualTagsCommand
from exactdocs.catalog.ports.driving import SetManualTags
from exactdocs.ingestion.models import TaggedPath


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogManualTags:
    """Implements ``ingestion.ports.driven.ManualTagStore`` using the catalog."""

    set_manual_tags: SetManualTags
    """The catalog's storing of a path's manual tags."""

    async def set_tags(self, library: str, path: str, tags: Sequence[str]) -> TaggedPath:
        """Store the path's manual tags; the catalog re-tags its manifests and says which.

        Args:
            library: The library ID.
            path: The article path.
            tags: Its manual tags.

        Returns:
            The stored tags and the manifests that were re-tagged.
        """
        done = await self.set_manual_tags(
            SetManualTagsCommand(library=library, path=path, tags=list(tags))
        )
        return TaggedPath(
            library=done.library,
            path=done.path,
            tags=tuple(done.tags),
            retagged={
                m.manifest_id: {a.path: tuple(a.tags) for a in m.articles} for m in done.retagged
            },
        )
