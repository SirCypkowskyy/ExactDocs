"""Ingestion's driven ports that the catalog serves."""

from dataclasses import dataclass
from typing import Self

from exactdocs.bootstrap.bridges import (
    CatalogCollector,
    CatalogCreationIds,
    CatalogImportedTags,
    CatalogKnownLibraries,
    CatalogLibraryIds,
    CatalogLibraryLogos,
    CatalogLibrarySettings,
    CatalogLibrarySources,
    CatalogManualTags,
    CatalogNewLibraries,
    CatalogStoredArticles,
    CatalogVersionCopier,
    CatalogVersionPublisher,
)
from exactdocs.bootstrap.connections._library_texts import CatalogLibraryTexts
from exactdocs.catalog import CatalogModule


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogForIngestion:
    """What ingestion asks the catalog: one bridge per driven port, named as ingestion names it."""

    sources: CatalogLibrarySources
    """Reads a library's repository, rules and renames."""
    versions: CatalogVersionPublisher
    """Stores, activates and discards the manifests of an import."""
    stored: CatalogStoredArticles
    """Finds the articles the catalog already holds."""
    imported_tags: CatalogImportedTags
    """Reads and replaces the tags an import gave a version."""
    copier: CatalogVersionCopier
    """Copies a manifest to another ref."""
    logos: CatalogLibraryLogos
    """Applies the logo found in a repository."""
    library_ids: CatalogLibraryIds
    """Tells whether a library ID exists."""
    creation_library_ids: CatalogCreationIds
    """Tells whether a proposed library ID is taken."""
    libraries: CatalogNewLibraries
    """Creates a library and discards one whose first import failed."""
    collector: CatalogCollector
    """Collects the catalog's garbage."""
    manual_tags: CatalogManualTags
    """Sets the tags a person gave an article."""
    settings: CatalogLibrarySettings
    """Sets a library's import settings."""
    texts: CatalogLibraryTexts
    """Stores a library title and description from its sources file."""
    known_libraries: CatalogKnownLibraries
    """Lists every library."""

    @classmethod
    def of(cls, catalog: CatalogModule) -> Self:
        """Connect each bridge to the catalog use cases it calls.

        Args:
            catalog: The catalog domain.

        Returns:
            The bridges.
        """
        return cls(
            sources=CatalogLibrarySources(
                get_library=catalog.get_library, list_renames=catalog.list_renames
            ),
            versions=CatalogVersionPublisher(
                store_manifest=catalog.store_manifest,
                activate_manifest=catalog.activate_manifest,
                discard_pending_manifests=catalog.discard_pending_manifests,
                apply_readme=catalog.apply_readme,
                apply_manual_tags_to=catalog.apply_manual_tags,
                replace_renames_of=catalog.replace_renames,
            ),
            stored=CatalogStoredArticles(find_stored_articles=catalog.find_stored_articles),
            imported_tags=CatalogImportedTags(
                get_version_tags=catalog.get_version_tags,
                set_imported_tags_of=catalog.set_imported_tags,
            ),
            copier=CatalogVersionCopier(copy_manifest=catalog.copy_manifest),
            logos=CatalogLibraryLogos(
                get_library=catalog.get_library, apply_logo=catalog.apply_logo
            ),
            library_ids=CatalogLibraryIds(get_library=catalog.get_library),
            creation_library_ids=CatalogCreationIds(
                is_library_id_taken=catalog.is_library_id_taken
            ),
            libraries=CatalogNewLibraries(
                create_library=catalog.create_library, discard_library=catalog.discard_library
            ),
            collector=CatalogCollector(collect_garbage=catalog.collect_garbage),
            manual_tags=CatalogManualTags(set_manual_tags=catalog.set_manual_tags),
            settings=CatalogLibrarySettings(set_library_settings=catalog.set_library_settings),
            texts=CatalogLibraryTexts(update_library=catalog.update_library),
            known_libraries=CatalogKnownLibraries(list_libraries=catalog.list_libraries),
        )
