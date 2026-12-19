"""Delete the throttle rows too old to matter."""

from datetime import datetime

from sqlalchemy import Column, delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.identity.adapters.driven.sqlite._stamps import to_stamp


async def prune(connection: AsyncConnection, moment: Column[str], before: datetime) -> None:
    """Delete the rows of ``moment``'s table whose ``moment`` is at or before ``before``.

    On PostgreSQL rows another transaction has locked are skipped (``SKIP LOCKED``), so the prune
    never waits: that transaction is writing them anyway. SQLite has no row locks (and renders no
    ``FOR UPDATE``); its writers take turns.

    Args:
        connection: The connection, in the writing transaction.
        moment: The time column the rows are aged by (its table has a ``key`` primary key).
        before: The oldest moment kept is just after this.
    """
    table = moment.table
    stale = select(table.c.key).where(moment <= to_stamp(before)).with_for_update(skip_locked=True)
    await connection.execute(delete(table).where(table.c.key.in_(stale)))
