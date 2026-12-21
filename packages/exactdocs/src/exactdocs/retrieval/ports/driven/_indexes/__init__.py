"""Index ports of retrieval: the stored chunks, the database's indexes and the external backends.

- ``_chunks``: the chunk sets and the rows of each manifest.
- ``_full_text``: the full-text index and its rebuild.
- ``_vectors``: the vector store and reading its vectors back.
- ``_backends``: what every external backend has, and the full-text and vector kinds.
- ``_native``: the optional fusion and reranking a vector backend may do itself.
"""

from exactdocs.retrieval.ports.driven._indexes._backends import (
    IndexBackend,
    SearchBackend,
    VectorBackend,
)
from exactdocs.retrieval.ports.driven._indexes._chunks import ChunkRepository
from exactdocs.retrieval.ports.driven._indexes._full_text import SearchIndex, SearchIndexMaintenance
from exactdocs.retrieval.ports.driven._indexes._native import NativeHybrid, NativeRerank
from exactdocs.retrieval.ports.driven._indexes._vectors import StoredVectors, VectorIndex

__all__ = [
    "ChunkRepository",
    "IndexBackend",
    "NativeHybrid",
    "NativeRerank",
    "SearchBackend",
    "SearchIndex",
    "SearchIndexMaintenance",
    "StoredVectors",
    "VectorBackend",
    "VectorIndex",
]
