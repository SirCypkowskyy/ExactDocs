"""The search index on PostgreSQL: its built-in full-text search, ranked with ``ts_rank_cd``.

`retrieval_search` (revision 0c4e8a2f6b19 in `exactdocs.bootstrap`) holds one row per stored
chunk, keyed by `retrieval_chunks.id` with a cascading foreign key, and the same four columns as
FTS5: the section's own heading, its ancestors, its text and `identifier_tokens` of them. PostgreSQL
computes `document` from them (the `simple` configuration, labels A to D). It is not BM25: ranking
follows the same column weights but may order close matches differently from SQLite. Where the
database has ParadeDB's `pg_search`, its BM25 (`pg_search.py`) answers over these same rows, and
this adapter still writes and rebuilds them (bootstrap chooses the engine at start).
"""

from exactdocs.retrieval.adapters.driven.postgres_fts._index import PostgresSearchIndex

__all__ = [
    "PostgresSearchIndex",
]
