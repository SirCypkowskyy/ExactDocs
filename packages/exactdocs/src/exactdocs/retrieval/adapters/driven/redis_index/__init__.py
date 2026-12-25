"""Redis (Query Engine) as the search and vector backend (#364): ``EXACTDOCS_*_BACKEND=redis``.

Every entry is one hash: ``<prefix>:search:<manifest>:<chunk>`` for the full-text index and
``<prefix>:space<id>:<manifest>:<chunk>`` for an embedding space. Each kind has its index, made
with ``FT.CREATE`` on the first write when missing: ``<prefix>:search``, and one
``<prefix>:space<id>`` per space with a ``VECTOR`` field of the space's dimensions (cosine). Both
carry ``manifest_id``, ``library``, ``version_id``, ``chunk_id`` and ``tags`` as ``TAG`` fields,
and every query filters on the asked versions' ``manifest_id`` (and the tags) in Redis, before
ranking, so another version's chunks are never returned. The text is indexed as
``identifier_tokens`` (whole identifiers and their parts), in three ``TEXT`` fields weighted as
the database's indexes weigh them (the section's heading, its ancestors, its text), ranked with
BM25. With the ``hybrid`` option, a space's hashes carry that text too and ``hybrid`` is one
``FT.HYBRID`` query (Redis 8.4 or later): the words and the vector, fused by Redis with
reciprocal rank fusion.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Its client, ``redis`` (redis-py), is the ``redis`` extra; only this package imports it.
"""

from exactdocs.retrieval.adapters.driven.redis_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.redis_index._hybrid import RedisHybridVectorBackend
from exactdocs.retrieval.adapters.driven.redis_index._search import RedisSearchBackend
from exactdocs.retrieval.adapters.driven.redis_index._vectors import RedisVectorBackend

__all__ = [
    "RedisHybridVectorBackend",
    "RedisSearchBackend",
    "RedisVectorBackend",
    "search_backend",
    "vector_backend",
]
