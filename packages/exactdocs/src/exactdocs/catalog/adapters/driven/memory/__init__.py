"""The catalog's stores in this process's memory, for tests. They are grouped like the SQL stores.

All of them work on one state: the logos write into ``InMemoryLibraryRepository``, activation moves
its versions, and the article stores read ``InMemoryManifestRepository``.
"""

from exactdocs.catalog.adapters.driven.memory._articles import (
    InMemoryArticleCounts,
    InMemoryArticleTitles,
    InMemoryImportedTags,
    InMemoryInstructionFiles,
    InMemoryStoredArticles,
)
from exactdocs.catalog.adapters.driven.memory._libraries import (
    InMemoryLibraryLogos,
    InMemoryLibraryRepository,
)
from exactdocs.catalog.adapters.driven.memory._manifests import (
    InMemoryManifestCopier,
    InMemoryManifestRepository,
)

__all__ = [
    "InMemoryArticleCounts",
    "InMemoryArticleTitles",
    "InMemoryImportedTags",
    "InMemoryInstructionFiles",
    "InMemoryLibraryLogos",
    "InMemoryLibraryRepository",
    "InMemoryManifestCopier",
    "InMemoryManifestRepository",
    "InMemoryStoredArticles",
]
