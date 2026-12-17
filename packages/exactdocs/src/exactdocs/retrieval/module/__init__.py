"""Retrieval's composition: ``RetrievalModule`` and the records its build takes.

``RetrievalModule.build`` takes the driven adapters in a few records, one per group a caller
supplies, and hands the construction to sub-builders, one per topic of driving ports, each with
a named result (docs/decisions/retrieval-sub-builders.md).
"""

from exactdocs.retrieval.module._inputs import (
    Agents,
    CatalogReads,
    IndexStores,
    ModelProviders,
    SearchPolicy,
    Spending,
)
from exactdocs.retrieval.module._retrieval import RetrievalModule

__all__ = [
    "Agents",
    "CatalogReads",
    "IndexStores",
    "ModelProviders",
    "RetrievalModule",
    "SearchPolicy",
    "Spending",
]
