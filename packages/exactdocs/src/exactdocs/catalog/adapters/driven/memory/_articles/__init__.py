"""The articles of stored manifests in memory: counted, titled, tagged and found again."""

from exactdocs.catalog.adapters.driven.memory._articles._counts import InMemoryArticleCounts
from exactdocs.catalog.adapters.driven.memory._articles._imported_tags import InMemoryImportedTags
from exactdocs.catalog.adapters.driven.memory._articles._instructions import (
    InMemoryInstructionFiles,
)
from exactdocs.catalog.adapters.driven.memory._articles._stored import InMemoryStoredArticles
from exactdocs.catalog.adapters.driven.memory._articles._titles import InMemoryArticleTitles

__all__ = [
    "InMemoryArticleCounts",
    "InMemoryArticleTitles",
    "InMemoryImportedTags",
    "InMemoryInstructionFiles",
    "InMemoryStoredArticles",
]
