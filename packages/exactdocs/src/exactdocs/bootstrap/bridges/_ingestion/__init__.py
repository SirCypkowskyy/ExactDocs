"""The bridges ingestion is built with: its driven ports, served by the catalog and retrieval."""

from exactdocs.bootstrap.bridges._ingestion._catalog_collector import CatalogCollector
from exactdocs.bootstrap.bridges._ingestion._catalog_creation_ids import CatalogCreationIds
from exactdocs.bootstrap.bridges._ingestion._catalog_imported_tags import CatalogImportedTags
from exactdocs.bootstrap.bridges._ingestion._catalog_known_libraries import CatalogKnownLibraries
from exactdocs.bootstrap.bridges._ingestion._catalog_library_ids import CatalogLibraryIds
from exactdocs.bootstrap.bridges._ingestion._catalog_library_logos import CatalogLibraryLogos
from exactdocs.bootstrap.bridges._ingestion._catalog_library_settings import CatalogLibrarySettings
from exactdocs.bootstrap.bridges._ingestion._catalog_library_sources import CatalogLibrarySources
from exactdocs.bootstrap.bridges._ingestion._catalog_manual_tags import CatalogManualTags
from exactdocs.bootstrap.bridges._ingestion._catalog_new_libraries import CatalogNewLibraries
from exactdocs.bootstrap.bridges._ingestion._catalog_removals import CatalogRemovals
from exactdocs.bootstrap.bridges._ingestion._catalog_stored_articles import CatalogStoredArticles
from exactdocs.bootstrap.bridges._ingestion._catalog_version_copier import CatalogVersionCopier
from exactdocs.bootstrap.bridges._ingestion._catalog_version_publisher import (
    CatalogVersionPublisher,
)
from exactdocs.bootstrap.bridges._ingestion._retrieval_chunk_index import RetrievalChunkIndex
from exactdocs.bootstrap.bridges._ingestion._retrieval_collector import RetrievalCollector
from exactdocs.bootstrap.bridges._ingestion._retrieval_guidance_policy import (
    RetrievalGuidancePolicy,
)
from exactdocs.bootstrap.bridges._ingestion._retrieval_version_embedder import (
    RetrievalVersionEmbedder,
)

__all__ = [
    "CatalogCollector",
    "CatalogCreationIds",
    "CatalogImportedTags",
    "CatalogKnownLibraries",
    "CatalogLibraryIds",
    "CatalogLibraryLogos",
    "CatalogLibrarySettings",
    "CatalogLibrarySources",
    "CatalogManualTags",
    "CatalogNewLibraries",
    "CatalogRemovals",
    "CatalogStoredArticles",
    "CatalogVersionCopier",
    "CatalogVersionPublisher",
    "RetrievalChunkIndex",
    "RetrievalCollector",
    "RetrievalGuidancePolicy",
    "RetrievalVersionEmbedder",
]
