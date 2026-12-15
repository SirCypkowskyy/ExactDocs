"""Choose the database search and vector adapters."""

from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.indexes.search_engine import PostgresSearchChoice
from exactdocs.bootstrap.indexes.text import TextIndex
from exactdocs.bootstrap.storage.database import is_libsql, is_postgres
from exactdocs.retrieval.adapters.driven.pg_search import PgSearchIndex
from exactdocs.retrieval.adapters.driven.postgres_fts import PostgresSearchIndex
from exactdocs.retrieval.adapters.driven.postgres_vectors import PostgresVectorIndex
from exactdocs.retrieval.adapters.driven.sqlite_fts import SqliteSearchIndex
from exactdocs.retrieval.adapters.driven.sqlite_vectors import SqliteVectorIndex
from exactdocs.retrieval.constants import PG_SEARCH_QUIET_SCANS


def vector_index(
    engine: AsyncEngine, *, sqlite_extension: Callable[[], str] | None = None
) -> PostgresVectorIndex | SqliteVectorIndex:
    """Pick the vector store of the database: pgvector on PostgreSQL, sqlite-vec on SQLite.

    On a libSQL server the SQLite store searches with libSQL's own vector functions.

    Neither loads anything here: the store is asked whether it can search only once an embedding
    model is configured.

    Args:
        engine: The database.
        sqlite_extension: Finds sqlite-vec's loadable extension (tests: one that cannot load).

    Returns:
        The store.
    """
    if is_postgres(engine):
        return PostgresVectorIndex(engine=engine)
    if is_libsql(engine):  # libSQL's own vectors: a server loads no extension (#474)
        return SqliteVectorIndex(engine=engine, native=True)
    if sqlite_extension is None:
        return SqliteVectorIndex(engine=engine)
    return SqliteVectorIndex(engine=engine, extension=sqlite_extension)


def search_index(
    engine: AsyncEngine,
) -> TextIndex:
    """Build the text index, deferring the PostgreSQL choice until after migration.

    Args:
        engine: The catalog database.

    Returns:
        The index for search and maintenance, and the PostgreSQL choice to make at startup.
    """
    if not is_postgres(engine):
        return TextIndex(index=SqliteSearchIndex(engine=engine))
    # The same rows either way; under pg_search, indexing a chunk set asks for no join scan.
    quiet = PostgresSearchIndex(engine=engine, write_settings=PG_SEARCH_QUIET_SCANS)
    choice = PostgresSearchChoice(
        full_text=PostgresSearchIndex(engine=engine), bm25=PgSearchIndex(engine=engine, table=quiet)
    )
    return TextIndex(index=choice, choice=choice)
