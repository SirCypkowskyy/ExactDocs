"""Look up the titles of a manifest's paths."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ArticleTitles, GetArticleTitlesQuery
from exactdocs.catalog.models import ManifestId
from exactdocs.catalog.ports.driven import ArticleTitleFinder


@dataclass(frozen=True, slots=True, kw_only=True)
class GetArticleTitlesUseCase:
    """Implements ``ports.driving.GetArticleTitles``."""

    titles: ArticleTitleFinder
    """Reads the manifest's entries."""

    async def __call__(self, query: GetArticleTitlesQuery) -> ArticleTitles:
        """Look the paths up in the manifest's entries.

        Args:
            query: The manifest and the paths.

        Returns:
            The titles found.
        """
        titles = await self.titles.titles(ManifestId(query.manifest_id), query.paths)
        return ArticleTitles(titles=dict(titles))
