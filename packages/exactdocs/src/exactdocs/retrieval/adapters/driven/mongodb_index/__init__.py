"""MongoDB (Atlas Search and Atlas Vector Search) as the search and vector backend (#363).

``EXACTDOCS_SEARCH_BACKEND=mongodb`` / ``EXACTDOCS_VECTOR_BACKEND=mongodb``. Every entry is one
document, ``_id`` ``{manifest_id, chunk_id}``: in the ``collection`` option's collection for the
full-text index, and in ``<collection>.space<id>`` for an embedding space. Each document carries
``manifest_id``, ``library``, ``version_id``, ``chunk_id`` and ``tags``, and the chunk's words as
``identifier_tokens`` (whole identifiers and their parts) in three fields weighted as the
database's indexes weigh them (the section's heading, its ancestors, its text). A space's
documents carry the vector too, as BSON float32.

The search indexes are created on the first write when missing, and the write waits until they
are queryable: an Atlas Search index (``$search``, BM25) over the words, with the five fields as
``token`` fields; an Atlas Vector Search index (``$vectorSearch``, cosine) per space, with them as
``filter`` fields. Every query filters on the asked versions' ``manifest_id`` (and the tags) in
MongoDB, before ranking, so another version's chunks are never returned. The search indexes
follow the collection a moment behind (``mongot`` reads its change stream), so every write marks
its documents (``write_id``) and returns once the indexes return them (a delete: once they no
longer do).

With the ``hybrid`` option (on by default) a space's documents carry the words too, with an Atlas
Search index of their own, and ``hybrid`` is one ``$rankFusion`` stage (reciprocal rank fusion of
``$search`` and ``$vectorSearch``, MongoDB 8.1 or later); on a server without it, the backend runs
both and fuses them with ExactDocs' own reciprocal rank fusion.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Its client, ``pymongo`` (its async API), is the ``mongodb`` extra; only this package imports it.
"""

from exactdocs.retrieval.adapters.driven.mongodb_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._hybrid import MongoHybridVectorBackend
from exactdocs.retrieval.adapters.driven.mongodb_index._search import MongoSearchBackend
from exactdocs.retrieval.adapters.driven.mongodb_index._vectors import MongoVectorBackend

__all__ = [
    "MongoHybridVectorBackend",
    "MongoSearchBackend",
    "MongoVectorBackend",
    "search_backend",
    "vector_backend",
]
