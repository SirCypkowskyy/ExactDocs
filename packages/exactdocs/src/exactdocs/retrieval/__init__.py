"""Retrieval domain: version-filtered search that returns verbatim excerpts with sources.

It owns the search indexes and vector stores, the search modes (BM25, vector, hybrid, hybrid
with HyDE and agentic, each optionally reranked), the answer cache, and the AI providers and
model roles behind them.
It reads the catalog, through a bridge, to know which versions a search may cover.

Public API for the composition root (``exactdocs.bootstrap``) only.

Docs: [AI retrieval](https://sircypkowskyy.github.io/ExactDocs/architecture/ai-retrieval/),
[Index backends](https://sircypkowskyy.github.io/ExactDocs/architecture/index-backends/),
[Embeddings](https://sircypkowskyy.github.io/ExactDocs/architecture/embeddings/).
"""

from exactdocs.retrieval.module import (
    Agents,
    CatalogReads,
    IndexStores,
    ModelProviders,
    RetrievalModule,
    SearchPolicy,
    Spending,
)

__all__ = [
    "Agents",
    "CatalogReads",
    "IndexStores",
    "ModelProviders",
    "RetrievalModule",
    "SearchPolicy",
    "Spending",
]
