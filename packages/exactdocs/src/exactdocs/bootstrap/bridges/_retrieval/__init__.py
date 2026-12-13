"""The bridges retrieval is built with: its driven ports, served by the catalog and identity."""

from exactdocs.bootstrap.bridges._retrieval._catalog_active_manifests import CatalogActiveManifests
from exactdocs.bootstrap.bridges._retrieval._catalog_article_suggestions import (
    CatalogArticleSuggestions,
)
from exactdocs.bootstrap.bridges._retrieval._catalog_article_titles import CatalogArticleTitles
from exactdocs.bootstrap.bridges._retrieval._catalog_default_versions import CatalogDefaultVersions
from exactdocs.bootstrap.bridges._retrieval._catalog_instruction_files import (
    CatalogInstructionFiles,
)
from exactdocs.bootstrap.bridges._retrieval._catalog_libraries import CatalogLibraries
from exactdocs.bootstrap.bridges._retrieval._catalog_library_versions import CatalogLibraryVersions
from exactdocs.bootstrap.bridges._retrieval._catalog_renamed_paths import CatalogRenamedPaths
from exactdocs.bootstrap.bridges._retrieval._catalog_searchable_versions import (
    CatalogSearchableVersions,
)
from exactdocs.bootstrap.bridges._retrieval._catalog_version_articles import CatalogVersionArticles
from exactdocs.bootstrap.bridges._retrieval._identity_searchers import IdentitySearchers

__all__ = [
    "CatalogActiveManifests",
    "CatalogArticleSuggestions",
    "CatalogArticleTitles",
    "CatalogDefaultVersions",
    "CatalogInstructionFiles",
    "CatalogLibraries",
    "CatalogLibraryVersions",
    "CatalogRenamedPaths",
    "CatalogSearchableVersions",
    "CatalogVersionArticles",
    "IdentitySearchers",
]
