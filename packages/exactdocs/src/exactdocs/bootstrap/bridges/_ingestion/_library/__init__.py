"""Ingestion's bridges for one library's own record: its ID, logo, settings, sources and texts."""

from exactdocs.bootstrap.bridges._ingestion._library._ids import CatalogLibraryIds
from exactdocs.bootstrap.bridges._ingestion._library._known import CatalogKnownLibrary
from exactdocs.bootstrap.bridges._ingestion._library._logos import CatalogLibraryLogos
from exactdocs.bootstrap.bridges._ingestion._library._settings import CatalogLibrarySettings
from exactdocs.bootstrap.bridges._ingestion._library._sources import CatalogLibrarySources
from exactdocs.bootstrap.bridges._ingestion._library._texts import CatalogLibraryTexts

__all__ = [
    "CatalogKnownLibrary",
    "CatalogLibraryIds",
    "CatalogLibraryLogos",
    "CatalogLibrarySettings",
    "CatalogLibrarySources",
    "CatalogLibraryTexts",
]
