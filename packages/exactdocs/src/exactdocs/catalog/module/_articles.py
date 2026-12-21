"""``ArticlePorts``: the use cases that list and read a version's articles and images."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.module._stand_ins import NoInstructions, ScannedEntries
from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleTitleFinder,
    EntrySearch,
    InstructionFileReader,
    LibraryRepository,
    ManifestRepository,
    StoredArticleFinder,
)
from exactdocs.catalog.ports.driving import (
    FindStoredArticles,
    GetArticle,
    GetArticleTitles,
    GetAsset,
    GetInstructionFiles,
    ListArticles,
)
from exactdocs.catalog.use_cases import (
    FindStoredArticlesUseCase,
    GetArticleTitlesUseCase,
    GetArticleUseCase,
    GetAssetUseCase,
    GetInstructionFilesUseCase,
    ListArticlesUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticlePorts:
    """Articles, the ports of ``CatalogModule`` with the same names."""

    list_articles: ListArticles
    """List the articles of a version (default version without a ref), sorted by path."""
    get_article: GetArticle
    """Read one article of a version (default version without a ref)."""
    get_asset: GetAsset
    """Read one image of a version (default version without a ref)."""
    get_article_titles: GetArticleTitles
    """Titles of a manifest's articles by path, for other domains (embedding input)."""
    get_instruction_files: GetInstructionFiles
    """The instruction files kept with a manifest, for other domains (agentic retrieval)."""
    find_stored_articles: FindStoredArticles
    """Return what the library's manifests hold for these files: same path, blob and version."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        access: AccessPolicy,
        titles: ArticleTitleFinder,
        stored_articles: StoredArticleFinder,
        entry_search: EntrySearch | None,
        instruction_files: InstructionFileReader | None,
    ) -> Self:
        """Build the article use cases.

        Args:
            repository: Stores the libraries and their versions.
            manifests: Stores the manifests with their articles and images.
            access: Library roles: what the caller may do with a library.
            titles: Looks article titles up by path.
            stored_articles: Finds stored articles by path and blob SHA.
            entry_search: Filters, sorts and pages entries in the store; without it every entry
                is read through ``manifests`` and sorted in memory (for tests).
            instruction_files: Reads the instruction files kept with a manifest; none without it.

        Returns:
            The article use cases.
        """
        return cls(
            list_articles=ListArticlesUseCase(
                repository=repository,
                manifests=manifests,
                entries=entry_search or ScannedEntries(manifests=manifests),
                access=access,
            ),
            get_article=GetArticleUseCase(
                repository=repository, manifests=manifests, access=access
            ),
            get_asset=GetAssetUseCase(repository=repository, manifests=manifests, access=access),
            get_article_titles=GetArticleTitlesUseCase(titles=titles),
            get_instruction_files=GetInstructionFilesUseCase(
                reader=instruction_files or NoInstructions()
            ),
            find_stored_articles=FindStoredArticlesUseCase(finder=stored_articles),
        )
