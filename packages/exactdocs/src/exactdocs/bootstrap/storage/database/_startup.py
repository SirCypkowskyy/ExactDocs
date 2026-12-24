"""What a server does with its database as it starts: migrate it, then check its session."""

import logging
import secrets
from pathlib import Path

from alembic import command
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.cancellation import being_cancelled
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.constants import MIGRATIONS, SESSION_PROBE
from exactdocs.bootstrap.storage.database._engines._open import is_postgres
from exactdocs.bootstrap.storage.database._location import shown_url
from exactdocs.bootstrap.storage.database._turn import migration_turn
from exactdocs.bootstrap.storage.revisions import alembic_config, upgrade_postgres

logger = logging.getLogger(__name__)


async def migrate(engine: AsyncEngine, *, location: Path = MIGRATIONS) -> None:
    """Bring the schema to the Alembic head (a no-op when it already is).

    Foreign keys are off while revisions run, because a batch alteration recreates a table and
    SQLite would otherwise apply ``ON DELETE CASCADE`` to the rows of the tables that reference
    it. ``PRAGMA foreign_key_check`` before the commit proves the revisions left no violation.
    Processes starting together on one SQLite file migrate one after the other (the later ones
    find nothing left to do): each first takes the migration turn (``migration_turn``, a file
    lock it waits for as long as another process's migration takes), then runs the revisions in
    a ``BEGIN IMMEDIATE`` transaction. SQLite's own wait for a lock (``BUSY_TIMEOUT_MS``) is not
    long enough on its own: it does not depend on how fast the machine migrates (#320).

    On PostgreSQL the revisions run in one transaction that first takes an advisory lock (the
    same turn-taking across processes), and the text columns of ExactDocs' tables are then given
    the "C" collation (see ``COLLATED_PREFIXES``).

    Args:
        engine: The database engine.
        location: The migrations directory.
    """
    if is_postgres(engine):
        async with engine.begin() as connection:
            await connection.run_sync(upgrade_postgres, location)
        return
    # The turn comes first, so the first connection's switch to WAL is taken in turn too.
    async with migration_turn(engine), engine.connect() as connection:
        await connection.execution_options(begin_immediate=True)
        # Raw cursor: the pragma is a no-op inside a transaction, which SQLAlchemy would begin.
        await connection.run_sync(_pragma, "foreign_keys=OFF")
        try:
            async with connection.begin():
                await connection.run_sync(_upgrade, location)
        finally:
            await connection.run_sync(_pragma, "foreign_keys=ON")


def _pragma(connection: Connection, pragma: str) -> None:
    """Run one ``PRAGMA`` on the raw DB-API connection, outside any transaction.

    Args:
        connection: The connection.
        pragma: The pragma and its value, e.g. ``foreign_keys=OFF``.
    """
    cursor = connection.connection.cursor()
    try:
        cursor.execute(f"PRAGMA {pragma}")
    finally:
        cursor.close()


def _upgrade(connection: Connection, location: Path) -> None:
    """Run the SQLite revisions up to the head, then prove they left no foreign key violation.

    Args:
        connection: The connection, in its ``BEGIN IMMEDIATE`` transaction.
        location: The migrations directory.

    Raises:
        StartupError: The revisions left foreign key violations (the transaction rolls back).
    """
    config = alembic_config(location)
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    violations = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    if violations:
        message = f"The migration left {len(violations)} foreign key violation(s); rolled back."
        raise StartupError(message)


async def warn_unless_session(engine: AsyncEngine) -> bool:
    """Warn when the PostgreSQL connection loses its session state between transactions.

    One pooled connection sets a session-level value (``set_config(..., false)``) in one
    transaction and reads it back in the next. Behind a pooler in transaction mode (PgBouncer's
    ``pool_mode = transaction``, Supabase's port 6543, another provider's) the second
    transaction may run on another server connection, or on one the pooler reset, and the value
    is gone. That is logged as one WARNING and the start goes on. The probe cannot prove the
    opposite: a transaction-mode pooler with one idle server connection keeps the value, so no
    warning is no guarantee. It opens no connection of its own (the pool's, checked out once)
    and costs three statements in two transactions; the last clears the value. SQLite has no
    session to lose: nothing is done. A probe that fails (a pooler that refuses
    ``set_config``, a dropped connection, a ``statement_timeout``) is logged as a WARNING too
    and the start goes on, unless the start is being cancelled.

    Args:
        engine: The database engine, already migrated.

    Returns:
        ``True`` when the value was lost and the warning logged.
    """
    if not is_postgres(engine):
        return False
    try:
        lost = await _session_is_lost(engine)
    except Exception as exc:
        if being_cancelled():  # the error replaced the start's cancellation: stop all the same
            raise
        logger.warning(
            "Could not check that the PostgreSQL connection (%s) keeps its session between "
            "transactions; the start goes on: %s",
            shown_url(engine.url),
            exc,
        )
        return False
    if not lost:
        return False
    logger.warning(
        "The PostgreSQL connection (%s) lost its session state between two transactions: "
        "EXACTDOCS_DATABASE_URL looks like a connection pooler in transaction mode, which "
        "ExactDocs does not support (its jobs, advisory locks and prepared statements need a "
        "session). Jobs may fail at random. Use a session connection instead: the pooler in "
        "session mode (PgBouncer's pool_mode = session; Supabase's session pooler, port 5432) "
        "or the direct connection to PostgreSQL.",
        shown_url(engine.url),
    )
    return True


async def _session_is_lost(engine: AsyncEngine) -> bool:
    """Set a session value in one transaction, read it in the next, then clear it.

    Clearing it matters behind a transaction-mode pooler that kept the value: the server
    connection is shared with other clients afterwards.

    Args:
        engine: A PostgreSQL engine.

    Returns:
        ``True`` when the second transaction did not see the value.
    """
    token = secrets.token_hex(8)
    async with engine.connect() as connection:
        async with connection.begin():
            await connection.execute(
                text("SELECT set_config(:name, :token, false)"),
                {"name": SESSION_PROBE, "token": token},
            )
        async with connection.begin():
            found = await connection.scalar(
                text("SELECT current_setting(:name, true)"), {"name": SESSION_PROBE}
            )
            await connection.execute(
                text("SELECT set_config(:name, '', false)"), {"name": SESSION_PROBE}
            )
    return found != token
