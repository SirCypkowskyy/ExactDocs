"""The records a caller fills to build retrieval: one per group of driven adapters it supplies."""

from exactdocs.retrieval.module._inputs._agents import Agents
from exactdocs.retrieval.module._inputs._catalog import CatalogReads
from exactdocs.retrieval.module._inputs._policy import SearchPolicy
from exactdocs.retrieval.module._inputs._providers import ModelProviders
from exactdocs.retrieval.module._inputs._spending import Spending
from exactdocs.retrieval.module._inputs._stores import IndexStores

__all__ = [
    "Agents",
    "CatalogReads",
    "IndexStores",
    "ModelProviders",
    "SearchPolicy",
    "Spending",
]
