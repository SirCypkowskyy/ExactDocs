"""Locate the SQLite database and read its schema revision."""

import contextlib
import sqlite3
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from exactdocs.bootstrap.cli.backup._error import BackupError
from exactdocs.bootstrap.settings import Settings


def database_path(settings: Settings) -> Path:
    """Return the SQLite file the settings name, without touching the disk.

    Args:
        settings: The instance's settings.

    Returns:
        The database file.

    Raises:
        BackupError: The database is not a SQLite file (PostgreSQL: use ``pg_dump``; a libSQL
            server: its own backups).
    """
    try:
        url = make_url(settings.effective_database_url)
    except ArgumentError as exc:
        message = "EXACTDOCS_DATABASE_URL is not a valid database URL."
        raise BackupError(message) from exc
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        message = (
            "exactdocs backup copies a SQLite database file; back up other databases with their "
            "own tools (PostgreSQL: pg_dump; a libSQL server: its own backups, or a Turso "
            "database's point-in-time restore)."
        )
        raise BackupError(message)
    return Path(url.database)


def revision_of(database: Path) -> str | None:
    """Read the schema revision of a database file.

    Args:
        database: The file.

    Returns:
        The Alembic revision, or ``None`` when there is none.
    """
    with contextlib.closing(
        sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)
    ) as db:
        try:
            row = db.execute("SELECT version_num FROM alembic_version").fetchone()
        except sqlite3.DatabaseError:  # no such table, or not a SQLite file at all
            return None
    return row[0] if row else None
