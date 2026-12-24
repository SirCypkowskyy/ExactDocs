"""LanceDB as the search and vector backend (#356): ``EXACTDOCS_*_BACKEND=lancedb``.

LanceDB is embedded: it stores Lance files in a local directory or under an object-store URI
(S3, GCS, Azure Blob), with no server. The search index is one table, ``<prefix>_chunks``; each
embedding space is one table, ``<prefix>_space_<id>``, made on the space's first write with the
space's dimensions. A row is one chunk of one version, keyed by its manifest and chunk IDs and
carrying its library and version, so every search is filtered to the asked manifests inside
LanceDB (``manifest_id IN (...)``, applied before ranking, as the tag filter is).

Full-text search is LanceDB's own (BM25 over three columns: the section's heading, its
ancestors' headings and its text, each as ``identifier_tokens`` gives it, boosted as the
database's indexes weigh them). The vector tables carry the same columns, so the vector backend
also implements ``NativeHybrid``: LanceDB's full-text search and its (exact, cosine) vector
search in one query, fused by its reciprocal rank fusion reranker.

**Writers.** Two processes upserting into one table at once leave duplicate rows (LanceDB's
commits are atomic, but a merge-insert does not see the rows another writer is adding). So, on a
local directory, every write takes an exclusive ``flock`` on ``.exactdocs-write.lock`` in it:
the server, its jobs and ``exactdocs index rebuild`` run in other processes take turns, and reads
never wait. An object store has no such lock: ExactDocs refuses an object-store URI unless the
operator sets ``single_writer = true``, stating that one process writes it.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Its client, ``lancedb`` (with ``pyarrow``), is the ``lancedb`` extra; only this package
imports it.
"""

from exactdocs.retrieval.adapters.driven.lancedb_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.lancedb_index._options import lancedb_settings
from exactdocs.retrieval.adapters.driven.lancedb_index._search import LanceDBSearchBackend
from exactdocs.retrieval.adapters.driven.lancedb_index._vectors import LanceDBVectorBackend

__all__ = [
    "LanceDBSearchBackend",
    "LanceDBVectorBackend",
    "lancedb_settings",
    "search_backend",
    "vector_backend",
]
