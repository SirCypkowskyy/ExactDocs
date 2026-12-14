"""Ports of the catalog domain, the ``Protocol`` types its use cases are written against.

- ``driving``: what the outside may ask of catalog. Driving adapters and bridges call these.
- ``driven``: what catalog needs from the outside. Driven adapters and bridges implement these.

This package re-exports the ports bootstrap and the tests import. Import any other from
``catalog.ports.driving`` or ``catalog.ports.driven``.
"""

from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleCounts,
    EntrySearch,
    ImportedTagWriter,
    InstructionFileReader,
    LibraryLogos,
    LibraryRepository,
    ManifestCopier,
    ManifestRepository,
    StoredArticleFinder,
)
from exactdocs.catalog.ports.driving import (
    ActivateManifest,
    CollectGarbage,
    DiscardPendingManifests,
    GetActiveManifest,
    GetArticle,
    GetAsset,
    GetInstructionFiles,
    GetLibrary,
    GetLogo,
    GetManifestStates,
    ListArticles,
    ListDefaultManifests,
    ListLibraries,
    ListRenames,
    ListTags,
    ListVersions,
    RemoveLibrary,
    RemoveVersion,
    ResolveRenamedPath,
    ResolveVersion,
    StoreManifest,
)

__all__ = [
    "AccessPolicy",
    "ActivateManifest",
    "ArticleCounts",
    "CollectGarbage",
    "DiscardPendingManifests",
    "EntrySearch",
    "GetActiveManifest",
    "GetArticle",
    "GetAsset",
    "GetInstructionFiles",
    "GetLibrary",
    "GetLogo",
    "GetManifestStates",
    "ImportedTagWriter",
    "InstructionFileReader",
    "LibraryLogos",
    "LibraryRepository",
    "ListArticles",
    "ListDefaultManifests",
    "ListLibraries",
    "ListRenames",
    "ListTags",
    "ListVersions",
    "ManifestCopier",
    "ManifestRepository",
    "RemoveLibrary",
    "RemoveVersion",
    "ResolveRenamedPath",
    "ResolveVersion",
    "StoreManifest",
    "StoredArticleFinder",
]
