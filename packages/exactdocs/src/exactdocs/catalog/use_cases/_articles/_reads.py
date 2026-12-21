"""Read one article of a version's active manifest."""

import asyncio
from dataclasses import dataclass

from exactdocs.catalog.constants import MAX_SUGGESTION_SCAN
from exactdocs.catalog.dtos import Article, ArticleInfo, GetArticleQuery
from exactdocs.catalog.errors import ArticleNotFoundError
from exactdocs.catalog.models import Access, Library, LibraryId, Version, VersionRef, close_paths
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import read_version, require
from exactdocs_kernel import section_link


@dataclass(frozen=True, slots=True, kw_only=True)
class GetArticleUseCase:
    """Implements ``ports.driving.GetArticle``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetArticleQuery) -> Article:
        """Read one article of the version's active manifest.

        Args:
            query: The version and the article path.

        Returns:
            The article with its text and metadata.

        Raises:
            ArticleNotFoundError: The version has no such article; the error names close matches.
        """
        await require(self.access, query.library, Access.READ)
        ref = VersionRef(query.ref) if query.ref else None
        library, version, notes = await read_version(self.repository, LibraryId(query.library), ref)
        stored = await self.manifests.get_article(library.id, version.ref, query.path)
        if stored is None:
            raise ArticleNotFoundError(
                str(library.id),
                str(version.ref),
                query.path,
                await self._close(library, version, query.path),
            )
        link = section_link(
            library.host.value, library.source_url, stored.commit_sha, stored.entry.path
        )
        info = ArticleInfo.from_stored(str(library.id), str(version.ref), stored, link)
        return Article.with_content(info, stored.content, notes=notes)

    async def _close(self, library: Library, version: Version, path: str) -> list[str]:
        """Paths of this version an agent may have meant (only looked up on a miss).

        Args:
            library: The library.
            version: The version.
            path: The path asked for.

        Returns:
            The close paths, best first; none when the version has no active manifest.
        """
        manifest = await self.manifests.get_active(library.id, version.ref)
        if manifest is None:
            return []
        paths = await self.manifests.list_paths(manifest.id, limit=MAX_SUGGESTION_SCAN)
        # difflib is CPU-bound: keep it off the event loop so a miss cannot stall other requests.
        return await asyncio.to_thread(close_paths, path, paths)
