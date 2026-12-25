"""Moments as stored text, schedules read from rows, and inserts that take ``ON CONFLICT``."""

from datetime import datetime

from sqlalchemy import Row, Table
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.ingestion.models import AutoSync


def conflict_insert(
    bind: AsyncConnection | AsyncEngine, table: Table
) -> sqlite.Insert | postgresql.Insert:
    """Return an ``INSERT`` that takes ``ON CONFLICT`` clauses, in the database's dialect.

    Args:
        bind: Where the statement runs (SQLite or PostgreSQL).
        table: The table to insert into.

    Returns:
        The statement; both dialects spell ``on_conflict_do_update``/``_nothing`` alike.
    """
    if bind.dialect.name == "postgresql":
        return postgres_insert(table)
    return sqlite_insert(table)


def stored_moment(moment: datetime | None) -> str | None:
    """Store a moment as ISO-8601 text with microseconds.

    Args:
        moment: The moment, or None.

    Returns:
        The text, or None.
    """
    return moment.isoformat(timespec="microseconds") if moment else None


def read_moment(text: str | None) -> datetime | None:
    """Read a moment stored by ``stored_moment``.

    Args:
        text: The stored text, or None.

    Returns:
        The moment, or None.
    """
    return datetime.fromisoformat(text) if text else None


def read_auto_sync(row: Row) -> AutoSync:
    """Read a schedule from its row.

    Args:
        row: A row of the schedules table.

    Returns:
        The schedule.
    """
    return AutoSync(
        library=row.library,
        tag_pattern=row.tag_pattern,
        keep_last=row.keep_last,
        interval_minutes=row.interval_minutes,
        sync_branches=bool(row.sync_branches),
        checked_at=read_moment(row.checked_at),
        last_error=row.last_error,
        revision=row.revision,
    )
