"""The vector backends: an index per embedding space."""

from exactdocs.retrieval.adapters.driven.azure_search_index._vectors._backend import (
    AzureVectorBackend,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._vectors._hybrid import (
    AzureHybridVectorBackend,
    AzureSemanticVectorBackend,
)

__all__ = ["AzureHybridVectorBackend", "AzureSemanticVectorBackend", "AzureVectorBackend"]
