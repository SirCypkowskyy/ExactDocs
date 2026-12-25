"""The schema revision a database is at, and whether this build can read it."""

from pathlib import Path
from urllib.parse import unquote, urlparse

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.database._engines._open import is_postgres
from exactdocs.bootstrap.storage.database._location import shown_url
from exactdocs.bootstrap.storage.revisions import alembic_config


async def current_revision(engine: AsyncEngine) -> str | None:
    """Return the schema revision the database is at, or ``None`` before the first migration.

    Args:
        engine: The database engine.

    Returns:
        The revision, or ``None``.
    """
    async with engine.connect() as connection:
        return await connection.run_sync(
            lambda sync: MigrationContext.configure(sync).get_current_revision()
        )


def schema_head() -> str | None:
    """Return the Alembic head revision this build migrates to.

    Returns:
        The head revision, or ``None`` if there are no revisions.
    """
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


async def check_schema_is_current(engine: AsyncEngine) -> None:
    """Refuse a database a reader cannot use: unreadable, not migrated, or newer than this build.

    Args:
        engine: The database engine.

    Raises:
        StartupError: The database cannot be read, or is not at this build's head revision.
    """
    script = ScriptDirectory.from_config(alembic_config())
    head = script.get_current_head()
    if is_postgres(engine):
        where = shown_url(engine.url)
        try:
            revision = await current_revision(engine)
        except OperationalError as exc:
            message = f"Cannot read the ExactDocs database at {where}: {exc.orig}."
            raise StartupError(message) from exc
        _refuse_revision(script, revision, head, where)
        return
    path = Path(unquote(urlparse(engine.url.database or "").path))
    try:
        revision = await current_revision(engine)
    except OperationalError as exc:
        message = (
            f"Cannot read {path}: {exc.orig}. In WAL mode SQLite must create {path.name}-wal and "
            f"{path.name}-shm next to the database when no server is running, and it cannot "
            f"in {path.parent}. Start `exactdocs serve`, or make the directory writable. Run "
            "stdio as the same user as the server: files created by another user can stop the "
            "server from starting later."
        )
        raise StartupError(message) from exc
    _refuse_revision(script, revision, head, str(path))


def _refuse_revision(
    script: ScriptDirectory, revision: str | None, head: str | None, where: str
) -> None:
    """Raise ``StartupError`` unless the database is at ``head``.

    Args:
        script: This build's revisions.
        revision: The database's revision.
        head: The revision this build needs.
        where: The database, as the message names it.

    Raises:
        StartupError: The database is behind, empty or ahead of this build.
    """
    if revision == head:
        return
    if revision and revision not in {r.revision for r in script.walk_revisions()}:
        message = (
            f"The ExactDocs database at {where} was migrated by a newer ExactDocs (revision "
            f"{revision}; this one knows up to {head}). Upgrade this ExactDocs "
            "(for uvx: `uvx --refresh exactdocs`)."
        )
        raise StartupError(message)
    found = f"at revision {revision}" if revision else "empty"
    message = (
        f"The ExactDocs database at {where} is {found}, but this version needs {head}. "
        "Start `exactdocs serve` to migrate it, then try again."
    )
    raise StartupError(message)
