"""Retrieval lists and reads a version's articles, through the catalog."""

from dataclasses import dataclass

from pydantic import ValidationError as PydanticValidationError

from exactdocs.catalog.dtos import GetArticleQuery, ListArticlesQuery
from exactdocs.catalog.dtos import TagFilter as CatalogTagFilter
from exactdocs.catalog.dtos import TagMatch as CatalogTagMatch
from exactdocs.catalog.ports.driving import GetArticle, ListArticles
from exactdocs.retrieval.models import (
    ArticleEntry,
    SearchableVersion,
    ServedArticle,
    ServedArticles,
    TagFilter,
)
from exactdocs_kernel import MAX_LIMIT, NotFoundError, ValidationError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogVersionArticles:
    """Implements ``retrieval.ports.driven.VersionArticles`` with the catalog's article reads.

    The catalog answers for a library and a ref, from the version's active manifest at that
    moment; each answer names that manifest, so the agentic explorer drops one from any other
    manifest than the one searched (a re-sync activated a new one meanwhile) and never reads
    another version's articles.
    """

    list_articles: ListArticles
    """The catalog's paged article list."""
    get_article: GetArticle
    """The catalog's article read."""

    async def list(
        self, version: SearchableVersion, prefix: str, limit: int, tag_filter: TagFilter
    ) -> ServedArticles | None:
        """List the version's articles under a folder that the tag filter keeps (one page).

        Args:
            version: The exact version.
            prefix: A folder; empty for every article.
            limit: How many at most (the catalog pages at ``MAX_LIMIT``).
            tag_filter: The search's tag filter, applied by the catalog.

        Returns:
            The articles and the manifest they come from; ``None`` when the folder is invalid
            or the version is gone.
        """
        try:
            query = ListArticlesQuery(
                library=version.library,
                ref=version.version,
                path_prefix=prefix,
                tag_filter=CatalogTagFilter(
                    tags=list(tag_filter.tags), match=CatalogTagMatch(tag_filter.match.value)
                ),
                limit=min(max(limit, 1), MAX_LIMIT),
            )
            page = await self.list_articles(query)
        except NotFoundError, ValidationError, PydanticValidationError:
            return None
        return ServedArticles(
            manifest_id=page.manifest_id,
            articles=tuple(ArticleEntry(path=a.path, title=a.title) for a in page.articles),
        )

    async def read(self, version: SearchableVersion, path: str) -> ServedArticle | None:
        """Read an article of the version.

        Args:
            version: The exact version.
            path: The article's path.

        Returns:
            Its Markdown and the manifest it comes from; ``None`` when there is no such article.
        """
        try:
            query = GetArticleQuery(library=version.library, ref=version.version, path=path)
            article = await self.get_article(query)
        except NotFoundError, ValidationError, PydanticValidationError:
            return None
        return ServedArticle(manifest_id=article.manifest_id, content=article.content)
