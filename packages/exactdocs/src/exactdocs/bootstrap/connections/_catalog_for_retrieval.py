"""Retrieval's driven ports that the catalog serves."""

from dataclasses import dataclass
from typing import Self

from exactdocs.bootstrap.bridges import (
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
)
from exactdocs.catalog import CatalogModule


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogForRetrieval:
    """What retrieval asks the catalog: one bridge per driven port, named as retrieval names it."""

    searchable: CatalogSearchableVersions
    """Resolves a ref to the version a search runs on."""
    libraries: CatalogLibraries
    """Lists the libraries and reads one."""
    defaults: CatalogDefaultVersions
    """Names every library's default version."""
    manifests: CatalogActiveManifests
    """Names the manifest a ref serves and the state of manifests."""
    renames: CatalogRenamedPaths
    """Follows a renamed article path."""
    suggestions: CatalogArticleSuggestions
    """Suggests articles near a path that was not found."""
    known_versions: CatalogLibraryVersions
    """Lists a library's versions."""
    article_titles: CatalogArticleTitles
    """Reads the titles of articles."""
    version_articles: CatalogVersionArticles
    """Lists and reads the articles of a version."""
    instruction_files: CatalogInstructionFiles
    """Reads a version's instruction files."""

    @classmethod
    def of(cls, catalog: CatalogModule) -> Self:
        """Connect each bridge to the catalog use cases it calls.

        Args:
            catalog: The catalog domain.

        Returns:
            The bridges.
        """
        return cls(
            searchable=CatalogSearchableVersions(
                get_library=catalog.get_library, get_active_manifest=catalog.get_active_manifest
            ),
            libraries=CatalogLibraries(
                list_libraries=catalog.list_libraries, get_library=catalog.get_library
            ),
            defaults=CatalogDefaultVersions(list_default_manifests=catalog.list_default_manifests),
            manifests=CatalogActiveManifests(
                get_active_manifest=catalog.get_active_manifest,
                get_manifest_states=catalog.get_manifest_states,
            ),
            renames=CatalogRenamedPaths(resolve_renamed_path=catalog.resolve_renamed_path),
            suggestions=CatalogArticleSuggestions(get_article=catalog.get_article),
            known_versions=CatalogLibraryVersions(get_library=catalog.get_library),
            article_titles=CatalogArticleTitles(get_article_titles=catalog.get_article_titles),
            version_articles=CatalogVersionArticles(
                list_articles=catalog.list_articles, get_article=catalog.get_article
            ),
            instruction_files=CatalogInstructionFiles(
                get_instruction_files=catalog.get_instruction_files
            ),
        )
