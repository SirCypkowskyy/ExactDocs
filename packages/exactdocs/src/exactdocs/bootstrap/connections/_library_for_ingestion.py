"""The bridges ingestion reads and changes one library's record through, built one by one.

``CatalogForIngestion.of`` puts them beside the bridges to the catalog's manifests and articles.
"""

from exactdocs.bootstrap.bridges import (
    CatalogLibraryIds,
    CatalogLibraryLogos,
    CatalogLibrarySettings,
    CatalogLibrarySources,
    CatalogLibraryTexts,
)
from exactdocs.catalog import CatalogModule


def library_sources(catalog: CatalogModule) -> CatalogLibrarySources:
    """Connect the bridge that reads a library's repository, rules and renames.

    Args:
        catalog: The catalog domain.

    Returns:
        The bridge.
    """
    return CatalogLibrarySources(get_library=catalog.get_library, list_renames=catalog.list_renames)


def library_logos(catalog: CatalogModule) -> CatalogLibraryLogos:
    """Connect the bridge that applies the logo found in a repository.

    Args:
        catalog: The catalog domain.

    Returns:
        The bridge.
    """
    return CatalogLibraryLogos(get_library=catalog.get_library, apply_logo=catalog.apply_logo)


def library_ids(catalog: CatalogModule) -> CatalogLibraryIds:
    """Connect the bridge that tells whether a library ID exists.

    Args:
        catalog: The catalog domain.

    Returns:
        The bridge.
    """
    return CatalogLibraryIds(get_library=catalog.get_library)


def library_settings(catalog: CatalogModule) -> CatalogLibrarySettings:
    """Connect the bridge that sets a library's import settings.

    Args:
        catalog: The catalog domain.

    Returns:
        The bridge.
    """
    return CatalogLibrarySettings(set_library_settings=catalog.set_library_settings)


def library_texts(catalog: CatalogModule) -> CatalogLibraryTexts:
    """Connect the bridge that stores a library's title and description from its sources file.

    Args:
        catalog: The catalog domain.

    Returns:
        The bridge.
    """
    return CatalogLibraryTexts(update_library=catalog.update_library)
