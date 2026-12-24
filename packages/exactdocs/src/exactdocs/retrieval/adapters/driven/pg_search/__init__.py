"""The search index on PostgreSQL with ParadeDB's `pg_search`: BM25, as FTS5 ranks on SQLite.

It reads the table PostgreSQL's full-text search keeps (`retrieval_search`, revision 0c4e8a2f6b19:
FTS5's four columns, the identifier column included) through a BM25 index on those columns
(`retrieval_search_bm25`), made at start by ``prepare`` when the database has the extension. The
rows are written, rebuilt and versioned by that table's own adapter (``table``): both engines
share them, so a database can move from one to the other without a rebuild. Words are cut as FTS5
cuts them (`_PG_SEARCH_PATTERN`); each field's BM25 score is boosted by FTS5's column weight.
"""

from exactdocs.retrieval.adapters.driven.pg_search._index import PgSearchIndex

__all__ = [
    "PgSearchIndex",
]
