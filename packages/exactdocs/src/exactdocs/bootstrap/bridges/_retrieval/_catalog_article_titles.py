"""Retrieval reads article titles, through the catalog."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.catalog.dtos import GetArticleTitlesQuery
from exactdocs.catalog.ports.driving import GetArticleTitles
from exactdocs.retrieval.models import ManifestPaths


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogArticleTitles:
    """Implements ``retrieval.ports.driven.ArticleTitles`` using the catalog (one query)."""

    get_article_titles: GetArticleTitles
    """The catalog's titles of a manifest's articles, by path."""

    async def titles(self, articles: ManifestPaths) -> Mapping[str, str]:
        """Look the paths up in the manifest's entries.

        Args:
            articles: The manifest and the article paths.

        Returns:
            The titles found (none for a manifest collected meanwhile).
        """
        found = await self.get_article_titles(
            GetArticleTitlesQuery(manifest_id=articles.manifest_id, paths=list(articles.paths))
        )
        return found.titles
