"""The vector backend: ``_queries`` asks a space's index, ``_backend`` writes to it."""

from exactdocs.retrieval.adapters.driven.elastic_index._vectors._backend import (
    ElasticVectorBackend,
)

__all__ = ["ElasticVectorBackend"]
