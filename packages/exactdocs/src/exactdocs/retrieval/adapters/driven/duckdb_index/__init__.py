"""DuckDB as the search and vector backend (#357): one embedded database file (extra ``duckdb``).

``EXACTDOCS_SEARCH_BACKEND=duckdb`` / ``EXACTDOCS_VECTOR_BACKEND=duckdb`` with
``[index_backends.duckdb] path = "/data/index.duckdb"``. Both backends may name the same file: a
process opens it once and shares it. Every table carries the library, the version and the
manifest of each chunk, so the file can be queried directly (with ExactDocs stopped).

- **Search**: ``exactdocs_search`` holds each chunk's text, tokenized the way the database's own
  FTS5 index is (whole words in the heading, path and text columns, identifier parts in a fourth),
  and DuckDB's ``fts`` extension ranks it with BM25, the columns weighted as in SQLite. The ``fts``
  index does not follow writes: a write marks it stale and the next search rebuilds it.
- **Vectors**: one table per embedding space, ``exactdocs_vectors_<space id>``, with a
  ``FLOAT[<dimensions>]`` column scanned with ``array_cosine_distance`` (core DuckDB, exact).
  The ``vss`` extension's HNSW index is not used: persisting it in a database file is still
  experimental in DuckDB 2.0 (``hnsw_enable_experimental_persistence``) and can lose the index on
  a crash.
- **Offline**: the ``fts`` extension is loaded from the file the ``duckdb-extension-fts`` wheel
  installed (DuckDB checks its signature), never downloaded; extension auto-install and
  auto-load are off, so DuckDB makes no outbound request.
- **One process**: DuckDB lets one process write a file. A second process (another server
  worker, ``exactdocs index check`` beside a running server) is refused at open, with a message
  saying so.
"""

from exactdocs.retrieval.adapters.driven.duckdb_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.duckdb_index._search import DuckDBSearchBackend
from exactdocs.retrieval.adapters.driven.duckdb_index._vectors import DuckDBVectorBackend

__all__ = [
    "DuckDBSearchBackend",
    "DuckDBVectorBackend",
    "search_backend",
    "vector_backend",
]
