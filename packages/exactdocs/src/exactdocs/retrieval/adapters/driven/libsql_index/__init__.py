"""libSQL as the search and vector backend (``libsql``, #358).

libSQL is the open-source fork of SQLite behind Turso. It has FTS5, as SQLite does, and native
vectors: an ``F32_BLOB(<dimensions>)`` column, a vector index (``libsql_vector_idx``, DiskANN) and
``vector_top_k`` to read it, with no extension to load. The backend holds a copy of each version,
as every external backend does (derived data, rebuilt from the database):

- **search**: one row per chunk of each version in ``<prefix>_search_entries`` and its FTS5 row
  in ``<prefix>_search`` (with the columns, tokenizer, ``bm25()`` weights and match of
  ExactDocs' SQLite index: ``FTS_COLUMNS``, ``fts_match``), so a search ranks as on SQLite. A
  table an older build made with other columns is rebuilt from its own rows when the backend
  opens;
- **vectors**: one table per embedding space, ``<prefix>_space_<id>``, with its vector index
  ``<prefix>_space_<id>_ann`` (cosine), listed in ``<prefix>_spaces``.

Every search names the versions (manifest IDs) it may look at, in SQL. A vector search asks the
index for enough neighbours that the asked versions' share of them fills the limit, keeps those,
and scans the asked versions' vectors exactly when the index cannot give enough of them (a small
version in a big space, a narrow tag filter): never a chunk of another version.

The ``url`` option says how libSQL is reached:

- a **libSQL server** (``sqld``, or Turso): ``libsql://``, ``https://`` or ``http://``, over the
  server's HTTP API (Hrana over HTTP, ``/v2/pipeline``) with ExactDocs' own HTTP client, so
  nothing more is installed and several ExactDocs processes and hosts share it. Its
  ``auth_token`` (a JWT) comes from the environment or ``auth_token_file``, never the TOML file;
- a **local file** (``file:<path>`` or a path): libSQL embedded in this process through the
  ``libsql`` package (the ``libsql`` extra, imported only then), on a thread of its own.
"""

from exactdocs.retrieval.adapters.driven.libsql_index._engines import (
    FileEngine,
    HttpEngine,
    StatementError,
)
from exactdocs.retrieval.adapters.driven.libsql_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.libsql_index._search import LibsqlSearchBackend
from exactdocs.retrieval.adapters.driven.libsql_index._vectors import LibsqlVectorBackend

__all__ = [
    "FileEngine",
    "HttpEngine",
    "LibsqlSearchBackend",
    "LibsqlVectorBackend",
    "StatementError",
    "search_backend",
    "vector_backend",
]

_StatementError = StatementError  # ruff: ignore[non-empty-init-module]
"""The name stored job steps know the error by."""
