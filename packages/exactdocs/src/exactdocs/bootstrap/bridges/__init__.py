"""Adapters that connect one domain's driven port to another domain's driving port.

This is how domains talk to each other without importing each other: the consumer declares a
port in its own language, and a bridge here translates to the provider's public use case.
Bridges are grouped by the domain that consumes them; one that serves several sits beside
the groups.
"""

from exactdocs.bootstrap.bridges._identity_access_policy import IdentityAccessPolicy
from exactdocs.bootstrap.bridges._ingestion import (
    CatalogCollector,
    CatalogCreationIds,
    CatalogImportedTags,
    CatalogKnownLibraries,
    CatalogKnownLibrary,
    CatalogLibraryIds,
    CatalogLibraryLogos,
    CatalogLibrarySettings,
    CatalogLibrarySources,
    CatalogLibraryTexts,
    CatalogManualTags,
    CatalogNewLibraries,
    CatalogRemovals,
    CatalogStoredArticles,
    CatalogVersionCopier,
    CatalogVersionPublisher,
    RetrievalChunkIndex,
    RetrievalCollector,
    RetrievalGuidancePolicy,
    RetrievalVersionEmbedder,
)
from exactdocs.bootstrap.bridges._retrieval import (
    CatalogActiveManifests,
    CatalogArticleSuggestions,
    CatalogArticleTitles,
    CatalogDefaultVersions,
    CatalogInstructionFiles,
    CatalogLibraries,
    CatalogLibraryVersions,
    CatalogRenamedPaths,
    CatalogSearchableVersions,
    CatalogVersionArticles,
    IdentitySearchers,
)
from exactdocs.bootstrap.bridges._usage import IdentityLeaderboardPeople

__all__ = [
    "CatalogActiveManifests",
    "CatalogArticleSuggestions",
    "CatalogArticleTitles",
    "CatalogCollector",
    "CatalogCreationIds",
    "CatalogDefaultVersions",
    "CatalogImportedTags",
    "CatalogInstructionFiles",
    "CatalogKnownLibraries",
    "CatalogKnownLibrary",
    "CatalogLibraries",
    "CatalogLibraryIds",
    "CatalogLibraryLogos",
    "CatalogLibrarySettings",
    "CatalogLibrarySources",
    "CatalogLibraryTexts",
    "CatalogLibraryVersions",
    "CatalogManualTags",
    "CatalogNewLibraries",
    "CatalogRemovals",
    "CatalogRenamedPaths",
    "CatalogSearchableVersions",
    "CatalogStoredArticles",
    "CatalogVersionArticles",
    "CatalogVersionCopier",
    "CatalogVersionPublisher",
    "IdentityAccessPolicy",
    "IdentityLeaderboardPeople",
    "IdentitySearchers",
    "RetrievalChunkIndex",
    "RetrievalCollector",
    "RetrievalGuidancePolicy",
    "RetrievalVersionEmbedder",
]
