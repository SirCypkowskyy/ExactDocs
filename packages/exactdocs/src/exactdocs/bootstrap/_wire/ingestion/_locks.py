"""The locks that order the changes to one library, shared by processes on PostgreSQL."""

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.storage.database import is_postgres
from exactdocs.ingestion import TagLocks
from exactdocs.ingestion.adapters.driven.postgres import PostgresLibraryLocks
from exactdocs.ingestion.ports.driven import LibraryLocks


def library_locks(engine: AsyncEngine, purpose: str) -> LibraryLocks:
    """Return per-library locks for one purpose (``tags``, ``settings``).

    On PostgreSQL they are advisory locks every process shares; on SQLite one process runs jobs
    and serves the API, so ``asyncio`` locks are enough.

    Args:
        engine: The app's database.
        purpose: What the locks order; each purpose has its own.

    Returns:
        The locks.
    """
    if is_postgres(engine):
        return PostgresLibraryLocks(engine=engine, purpose=purpose)
    return TagLocks()
