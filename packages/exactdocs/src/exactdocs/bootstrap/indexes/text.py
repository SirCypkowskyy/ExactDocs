"""The database's text index and its startup work."""

from dataclasses import dataclass

from exactdocs.bootstrap.indexes.search_engine import PostgresSearchChoice
from exactdocs.retrieval.adapters.driven.sqlite_fts import SqliteSearchIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class TextIndex:
    """SQLite is ready immediately. PostgreSQL chooses its engine after migration."""

    index: SqliteSearchIndex | PostgresSearchChoice
    """Serves both search and maintenance."""
    choice: PostgresSearchChoice | None = None
    """The pending engine choice, if any."""
