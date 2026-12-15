"""Select the persistence adapters for catalog reads and writes."""

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.access.unrestricted import UnrestrictedAccess
from exactdocs.bootstrap.bridges import IdentityAccessPolicy
from exactdocs.catalog import CatalogModule
from exactdocs.catalog.adapters.driven.sqlite import (
    SqliteArticleCounts,
    SqliteArticleTitles,
    SqliteEntrySearch,
    SqliteImportedTags,
    SqliteInstructionFiles,
    SqliteLibraryLogos,
    SqliteLibraryRepository,
    SqliteManifestCopier,
    SqliteManifestRepository,
    SqliteStoredArticles,
)

type ReadAccess = IdentityAccessPolicy | UnrestrictedAccess
"""The same access policy governs catalog reads and retrieval in each startup mode."""


def build_catalog(engine: AsyncEngine, access: ReadAccess) -> CatalogModule:
    """Wire the catalog for either startup mode.

    Args:
        engine: The catalog database.
        access: The server policy or open access for the read-only process.

    Returns:
        The catalog with its library and manifest stores.
    """
    return CatalogModule.build(
        repository=SqliteLibraryRepository(engine=engine),
        manifests=SqliteManifestRepository(engine=engine),
        imported_tags=SqliteImportedTags(engine=engine),
        stored_articles=SqliteStoredArticles(engine=engine),
        copier=SqliteManifestCopier(engine=engine),
        article_titles=SqliteArticleTitles(engine=engine),
        instruction_files=SqliteInstructionFiles(engine=engine),
        access=access,
        entry_search=SqliteEntrySearch(engine=engine),
        logos=SqliteLibraryLogos(engine=engine),
        article_counts=SqliteArticleCounts(engine=engine),
    )
