"""``SqliteAutoSyncStore``: the schedules of libraries checked on their own."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven.sqlite._rows import (
    conflict_insert,
    read_auto_sync,
    stored_moment,
)
from exactdocs.ingestion.adapters.driven.sqlite._tables import auto_syncs
from exactdocs.ingestion.models import AutoSync


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteAutoSyncStore:
    """Implements ``ports.driven.AutoSyncStore``: one row per library checked on its own."""

    engine: AsyncEngine
    """The database the schedules table lives in."""

    async def get(self, library: str) -> AutoSync | None:
        """Return the library's schedule, or ``None``.

        Args:
            library: The library ID.

        Returns:
            The schedule, or ``None`` when the library has none.
        """
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(select(auto_syncs).where(auto_syncs.c.library == library))
            ).first()
        return None if row is None else read_auto_sync(row)

    async def save(self, auto_sync: AutoSync) -> None:
        """Store the schedule, replacing the library's earlier one.

        Args:
            auto_sync: The schedule.
        """
        values = {
            "tag_pattern": auto_sync.tag_pattern,
            "keep_last": auto_sync.keep_last,
            "interval_minutes": auto_sync.interval_minutes,
            "sync_branches": auto_sync.sync_branches,
            "checked_at": stored_moment(auto_sync.checked_at),
            "last_error": auto_sync.last_error,
            "revision": auto_sync.revision,
        }
        statement = conflict_insert(self.engine, auto_syncs).values(
            library=auto_sync.library, **values
        )
        statement = statement.on_conflict_do_update(
            index_elements=[auto_syncs.c.library], set_=values
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def delete(self, library: str) -> None:
        """Forget the library's schedule.

        Args:
            library: The library ID.
        """
        async with self.engine.begin() as connection:
            await connection.execute(delete(auto_syncs).where(auto_syncs.c.library == library))

    async def record_check(self, read: AutoSync, checked: AutoSync) -> bool:
        """Compare and set: store the check only on the row the check read.

        Args:
            read: The schedule as the check read it.
            checked: The same schedule with the check's ``checked_at`` and ``last_error``.

        Returns:
            True when the row still had ``read``'s revision and ``checked_at`` and was updated.
        """
        before = stored_moment(read.checked_at)
        statement = (
            update(auto_syncs)
            .where(
                auto_syncs.c.library == read.library,
                auto_syncs.c.revision == read.revision,
                auto_syncs.c.checked_at.is_(None)
                if before is None
                else auto_syncs.c.checked_at == before,
            )
            .values(checked_at=stored_moment(checked.checked_at), last_error=checked.last_error)
        )
        async with self.engine.begin() as connection:
            return (await connection.execute(statement)).rowcount == 1

    async def list_all(self) -> Sequence[AutoSync]:
        """Return every schedule, by library.

        Returns:
            The schedules, ordered by library ID.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(select(auto_syncs).order_by(auto_syncs.c.library))
            return [read_auto_sync(row) for row in rows]
