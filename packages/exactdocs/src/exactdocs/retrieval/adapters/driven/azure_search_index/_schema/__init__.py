"""The schema of an index: what ExactDocs defines, and whether an existing one serves."""

from exactdocs.retrieval.adapters.driven.azure_search_index._schema._definition import (
    index_definition,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._schema._mismatch import (
    index_mismatch,
    semantic_mismatch,
    with_semantic,
)

__all__ = ["index_definition", "index_mismatch", "semantic_mismatch", "with_semantic"]
