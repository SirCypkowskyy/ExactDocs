"""Retrieval suggests articles near a missing path, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.dtos import GetArticleQuery
from exactdocs.catalog.errors import ArticleNotFoundError as CatalogArticleNotFoundError
from exactdocs.catalog.ports.driving import GetArticle
from exactdocs.retrieval.models import DocTarget
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogArticleSuggestions:
    """Implements ``retrieval.ports.driven.ArticleSuggestions`` with ``read_article``'s matches."""

    get_article: GetArticle
    """The catalog's article read; its miss carries the close paths."""

    async def close_to(self, target: DocTarget, path: str) -> Sequence[str]:
        """Ask the catalog for the article and keep the close matches of its miss.

        Args:
            target: The exact library version.
            path: The path retrieval has no chunks for.

        Returns:
            The catalog's close matches; empty when it finds the article or knows nothing.
        """
        try:
            await self.get_article(
                GetArticleQuery(library=target.library, ref=target.version, path=path)
            )
        except CatalogArticleNotFoundError as missing:
            # The catalog forgives a leading `v` (#605): only this exact version's paths count.
            return missing.close_matches if missing.ref == target.version else ()
        except NotFoundError:
            return ()
        return ()  # the catalog has it but retrieval has no chunks: no path to suggest
