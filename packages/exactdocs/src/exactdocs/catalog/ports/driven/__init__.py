"""Driven (secondary) ports: what the catalog needs from infrastructure."""

from exactdocs.catalog.ports.driven._articles import (
    ArticleCounts,
    ArticleTitleFinder,
    EntrySearch,
    ImportedTagWriter,
    InstructionFileReader,
    StoredArticleFinder,
)
from exactdocs.catalog.ports.driven._libraries import AccessPolicy, LibraryLogos, LibraryRepository
from exactdocs.catalog.ports.driven._manifests import ManifestCopier, ManifestRepository

__all__ = [
    "AccessPolicy",
    "ArticleCounts",
    "ArticleTitleFinder",
    "EntrySearch",
    "ImportedTagWriter",
    "InstructionFileReader",
    "LibraryLogos",
    "LibraryRepository",
    "ManifestCopier",
    "ManifestRepository",
    "StoredArticleFinder",
]
