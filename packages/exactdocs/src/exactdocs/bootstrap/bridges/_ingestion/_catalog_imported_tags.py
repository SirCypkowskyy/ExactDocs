"""Ingestion reads and replaces a version's imported tags, through the catalog."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.bootstrap.bridges._ingestion._catalog_tag_sources import tag_sources
from exactdocs.catalog.dtos import GetVersionTagsQuery, ImportedArticleTags, SetImportedTagsCommand
from exactdocs.catalog.ports.driving import GetVersionTags, SetImportedTags
from exactdocs.ingestion.models import ImportedTags, StoredArticleTags, StoredTags
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogImportedTags:
    """Implements ``ingestion.ports.driven.ImportedTagStore`` using the catalog."""

    get_version_tags: GetVersionTags
    """The catalog's read of a version's tag sources."""
    set_imported_tags_of: SetImportedTags
    """The catalog's storing of a manifest's imported tags."""

    async def stored_tags(self, library: str, ref: str) -> StoredTags | None:
        """Read the active manifest's tag sources; ``None`` for an unknown or empty version.

        Args:
            library: The library ID.
            ref: The version.

        Returns:
            The manifest and each article's front matter and tags, or ``None``.
        """
        try:
            found = await self.get_version_tags(GetVersionTagsQuery(library=library, ref=ref))
        except NotFoundError:
            return None
        if found.manifest_id is None:
            return None
        return StoredTags(
            manifest_id=found.manifest_id,
            articles=tuple(
                StoredArticleTags(path=a.path, front_matter=a.front_matter, tags=tuple(a.tags))
                for a in found.articles
            ),
        )

    async def set_imported_tags(
        self, manifest_id: str, tags: Mapping[str, ImportedTags]
    ) -> dict[str, tuple[str, ...]]:
        """Write the imported tags and their sources; return every tag of the articles that changed.

        Args:
            manifest_id: The manifest.
            tags: The imported tags of each article, with their sources, by path.

        Returns:
            Every tag of each changed article, by path.
        """
        done = await self.set_imported_tags_of(
            SetImportedTagsCommand(
                manifest_id=manifest_id,
                articles=[
                    ImportedArticleTags(path=p, tags=list(t.tags), tag_sources=tag_sources(t))
                    for p, t in tags.items()
                ],
            )
        )
        return {a.path: tuple(a.tags) for a in done.articles}
