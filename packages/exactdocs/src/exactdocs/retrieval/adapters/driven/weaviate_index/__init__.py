"""Weaviate as the search and vector backend (#359), ``weaviate`` in either backend setting.

``EXACTDOCS_SEARCH_BACKEND=weaviate`` and/or ``EXACTDOCS_VECTOR_BACKEND=weaviate``. The search
index is one collection, ``<collection>_search``; each embedding space is one collection,
``<collection>_space<id>``. Either is created on its first write when it is missing, with
ExactDocs' own (self-provided) vectors only: no Weaviate vectorizer, so no Weaviate module
ever calls a model provider. An object is one chunk of one version (its UUID is derived from the
manifest and chunk IDs) carrying the ``manifest_id``, ``library``, ``version_id``, ``chunk_id``,
``article_path`` and ``tags`` properties, and its words in three BM25-searchable properties
(``heading``, ``path``, ``body``: ``identifier_tokens``, boosted as the database's FTS columns).
Every query filters on the asked versions' ``manifest_id`` (and the tags) in Weaviate, before
ranking, so another version's chunks are never returned. Keyword search is Weaviate's BM25
query, vector search its ``near_vector`` query, and ``hybrid`` (``NativeHybrid``) its hybrid
query, which fuses both in one request.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Its client, ``weaviate-client`` (v4), is the ``weaviate`` extra; only this package imports it.
"""

from exactdocs.retrieval.adapters.driven.weaviate_index._config import endpoint_of, grpc_endpoint
from exactdocs.retrieval.adapters.driven.weaviate_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.weaviate_index._objects import object_id
from exactdocs.retrieval.adapters.driven.weaviate_index._search import WeaviateSearchBackend
from exactdocs.retrieval.adapters.driven.weaviate_index._vectors import WeaviateVectorBackend

__all__ = [
    "WeaviateSearchBackend",
    "WeaviateVectorBackend",
    "endpoint_of",
    "grpc_endpoint",
    "object_id",
    "search_backend",
    "vector_backend",
]
