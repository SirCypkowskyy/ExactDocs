"""SQLite FTS5 as the search index of a SQLite database.

The FTS5 table `retrieval_search` (and the trigger that empties it with `retrieval_chunks`) is
created by an Alembic revision in `exactdocs.bootstrap`. Its rowid is `retrieval_chunks.id`,
the explicit INTEGER PRIMARY KEY, so one entry exists per stored chunk, not per manifest, and
neither VACUUM nor a table rebuild can detach an entry from its chunk. The tokenizer keeps
`-_.` inside a token (see `identifier_tokens`). Columns and their weights: `FTS_COLUMNS`.
"""

from exactdocs.retrieval.adapters.driven.sqlite_fts._index import SqliteSearchIndex
from exactdocs.retrieval.adapters.driven.sqlite_fts._queries import fts_match
from exactdocs.retrieval.adapters.driven.sqlite_fts._rows import fts_row

__all__ = [
    "SqliteSearchIndex",
    "fts_match",
    "fts_row",
]
