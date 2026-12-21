"""Look files up in every manifest of a library."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import FindStoredArticlesQuery, StoredArticleOut, StoredArticles
from exactdocs.catalog.models import LibraryId, VersionRef
from exactdocs.catalog.ports.driven import StoredArticleFinder


@dataclass(frozen=True, slots=True, kw_only=True)
class FindStoredArticlesUseCase:
    """Implements ``ports.driving.FindStoredArticles``."""

    finder: StoredArticleFinder
    """Finds what earlier imports stored for a file."""

    async def __call__(self, query: FindStoredArticlesQuery) -> StoredArticles:
        """Look the files up in every manifest of the library.

        Args:
            query: The library, the version imported, the parser version and the files.

        Returns:
            What is stored for the files found.
        """
        files = {(f.path, f.blob_sha) for f in query.files}
        found = await self.finder.find_articles(
            LibraryId(query.library),
            None if query.ref is None else VersionRef(query.ref),
            query.content_version,
            files,
        )
        return StoredArticles(
            articles=[
                StoredArticleOut(
                    path=a.entry.path,
                    blob_sha=a.entry.blob_sha,
                    title=a.entry.title,
                    front_matter=a.entry.front_matter,
                    content=a.content,
                )
                for a in found
            ]
        )
