"""Ingestion finds the articles already stored, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.dtos import FindStoredArticlesQuery, StoredFileIn
from exactdocs.catalog.ports.driving import FindStoredArticles
from exactdocs.ingestion.models import StoredArticle


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogStoredArticles:
    """Implements ``ingestion.ports.driven.StoredArticleSource`` using the catalog."""

    find_stored_articles: FindStoredArticles
    """The catalog's lookup of articles already stored for blobs."""

    async def find(
        self, library: str, ref: str, parser_version: int, files: Sequence[tuple[str, str]]
    ) -> list[StoredArticle]:
        """Ask the catalog; the parser version is its content version (see ``store_command``).

        Args:
            library: The library ID.
            ref: The version.
            parser_version: The parser version the stored texts must have been made with.
            files: ``(path, blob SHA)`` of each file.

        Returns:
            The articles already stored for those files.
        """
        found = await self.find_stored_articles(
            FindStoredArticlesQuery(
                library=library,
                ref=ref,
                content_version=parser_version,
                files=[StoredFileIn(path=path, blob_sha=sha) for path, sha in files],
            )
        )
        return [
            StoredArticle(
                path=a.path,
                blob_sha=a.blob_sha,
                title=a.title,
                front_matter=a.front_matter,
                content=a.content,
            )
            for a in found.articles
        ]
