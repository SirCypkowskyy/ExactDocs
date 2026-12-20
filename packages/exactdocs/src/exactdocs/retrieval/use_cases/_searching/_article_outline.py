"""The heading tree of an article, with a chunk ID per heading."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ArticleOutlineOut, ArticleOutlineQuery
from exactdocs.retrieval.errors import ArticleNotFoundError
from exactdocs.retrieval.models import Access, DocTarget
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    ArticleSuggestions,
    ChunkRepository,
    LibraryVersions,
    SearchableVersions,
)
from exactdocs.retrieval.use_cases._access import require
from exactdocs.retrieval.use_cases._outline import outline
from exactdocs.retrieval.use_cases._searching._versions import asked_version


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleOutlineUseCase:
    """Implements ``ports.driving.ArticleOutline``."""

    versions: SearchableVersions
    """Which version answers: the exact ref, or the default one."""
    chunks: ChunkRepository
    """The article's chunk rows in that version's active manifest."""
    suggestions: ArticleSuggestions | None = None
    """Close paths for a miss, as ``read_article`` lists them; none without it."""
    known: LibraryVersions | None = None
    """The library's imported versions: a ref with or without a leading ``v`` finds its version,
    and a ref that names none is told them (#605); only the exact ref without it."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ArticleOutlineQuery) -> ArticleOutlineOut:
        """Build the outline from the article's chunk rows in the version's active manifest.

        Args:
            query: The library, the exact ref (or none for the default version) and the path.

        Returns:
            The heading tree with a chunk ID per heading and the version that answered; a ref
            that names no version raises ``asked_version``'s error.

        Raises:
            ArticleNotFoundError: The version has no article at this path.
        """
        await require(self.access, query.library, Access.READ)
        version, notes = await asked_version(self.versions, self.known, query.library, query.ref)
        sections = await self.chunks.article(version.manifest_id, query.path)
        if not sections:
            target = DocTarget(library=version.library, version=version.version)
            close = await self.suggestions.close_to(target, query.path) if self.suggestions else ()
            raise ArticleNotFoundError(version.library, version.version, query.path, close)
        return ArticleOutlineOut.from_model(
            version, query.path, outline(sections), chunks=len(sections), notes=notes
        )
