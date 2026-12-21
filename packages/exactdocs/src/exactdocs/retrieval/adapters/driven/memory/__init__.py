"""In-memory driven adapters of retrieval: the reference implementations of its ports (tests).

``_chunks`` holds the chunks and the reference search index, ``_vectors`` the reference vector
index and the hash embeddings, ``_settings`` the retrieval settings, ``_spend`` the AI spend
ledger, prices and call rates, ``_caches`` the answer caches; the catalog's libraries and
default versions and the searching account are fixed lists.
"""

from exactdocs.retrieval.adapters.driven.memory._caches import (
    InMemoryAgentAnswerCache,
    InMemoryHypothesisCache,
    ReadOnlyAgentAnswerCache,
    ReadOnlyHypothesisCache,
)
from exactdocs.retrieval.adapters.driven.memory._chunks import (
    InMemoryChunkRepository,
    InMemorySearchIndex,
)
from exactdocs.retrieval.adapters.driven.memory._default_versions import InMemoryDefaultVersions
from exactdocs.retrieval.adapters.driven.memory._libraries import InMemoryLibraries
from exactdocs.retrieval.adapters.driven.memory._searchers import StaticSearchers
from exactdocs.retrieval.adapters.driven.memory._settings import (
    InMemoryLibraryModes,
    InMemoryModeSettings,
    InMemoryProviderProfiles,
    InMemoryRoleThinkingLevels,
)
from exactdocs.retrieval.adapters.driven.memory._spend import (
    InMemoryCallRates,
    InMemorySpendLedger,
    ReadOnlySpendLedger,
    StaticPrices,
)
from exactdocs.retrieval.adapters.driven.memory._vectors import (
    HashEmbeddingModels,
    HashEmbeddings,
    InMemoryVectorIndex,
)

__all__ = [
    "HashEmbeddingModels",
    "HashEmbeddings",
    "InMemoryAgentAnswerCache",
    "InMemoryCallRates",
    "InMemoryChunkRepository",
    "InMemoryDefaultVersions",
    "InMemoryHypothesisCache",
    "InMemoryLibraries",
    "InMemoryLibraryModes",
    "InMemoryModeSettings",
    "InMemoryProviderProfiles",
    "InMemoryRoleThinkingLevels",
    "InMemorySearchIndex",
    "InMemorySpendLedger",
    "InMemoryVectorIndex",
    "ReadOnlyAgentAnswerCache",
    "ReadOnlyHypothesisCache",
    "ReadOnlySpendLedger",
    "StaticPrices",
    "StaticSearchers",
]
