"""Chunks in memory: the repository and the reference search index."""

from exactdocs.retrieval.adapters.driven.memory._chunks._repository import InMemoryChunkRepository
from exactdocs.retrieval.adapters.driven.memory._chunks._search_index import InMemorySearchIndex

__all__ = ["InMemoryChunkRepository", "InMemorySearchIndex"]
