"""Qdrant as the vector backend (#355): ``EXACTDOCS_VECTOR_BACKEND=qdrant``.

Each embedding space is one collection, ``<collection>_space<id>``, created on the space's first
write with the space's dimensions and cosine distance, and keyword indexes on the payload fields
every search filters on (``manifest_id``, ``library``, ``tags``). A point is one chunk of one
version (its ID is derived from the manifest and chunk IDs), so a search filtered to a version's
manifest never sees another version's chunks. With the ``hybrid`` option, each point also carries
a sparse vector of its words (BM25 term weights; Qdrant applies the IDF), and ``hybrid`` asks
Qdrant once, fusing the sparse and dense prefetches with reciprocal rank fusion.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Its client, ``qdrant-client``, is the ``qdrant`` extra; only this package imports it.
"""

from exactdocs.retrieval.adapters.driven.qdrant_index._factories import vector_backend
from exactdocs.retrieval.adapters.driven.qdrant_index._hybrid import QdrantHybridVectorBackend
from exactdocs.retrieval.adapters.driven.qdrant_index._points import (
    point_id,
    query_words,
    words_vector,
)
from exactdocs.retrieval.adapters.driven.qdrant_index._vectors import QdrantVectorBackend

__all__ = [
    "QdrantHybridVectorBackend",
    "QdrantVectorBackend",
    "point_id",
    "query_words",
    "vector_backend",
    "words_vector",
]
