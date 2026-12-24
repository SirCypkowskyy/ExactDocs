"""The spend ledger: an upsert per row."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import batched

from sqlalchemy import Table, select, tuple_
from sqlalchemy.dialects.postgresql import Insert as PostgresInsert
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import Insert as SqliteInsert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._spending._rows import (
    old_replays,
    spend_key,
    spend_row,
)
from exactdocs.retrieval.adapters.driven.sqlite._tables import ai_spend, ai_spend_replays
from exactdocs.retrieval.constants._indexes import VECTOR_BATCH
from exactdocs.retrieval.constants._spending import SPEND_COUNTERS
from exactdocs.retrieval.models import SpendEntry, SpendKey


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteSpendLedger:
    """Implements ``ports.driven.SpendLedger`` with an upsert per row (``retrieval_ai_spend``).

    Atomic on SQLite and PostgreSQL alike, so processes sharing a database add up correctly.
    """

    engine: AsyncEngine
    """The database."""

    def _insert(self, table: Table) -> PostgresInsert | SqliteInsert:
        """Start an ``INSERT`` of the database's dialect (both have ``ON CONFLICT``).

        Args:
            table: The table.

        Returns:
            The statement.
        """
        if self.engine.dialect.name == "postgresql":
            return postgres_insert(table)
        return sqlite_insert(table)

    async def add(self, entries: Sequence[SpendEntry]) -> None:
        """Add each entry to its row in one transaction; a missing row is created.

        An entry whose replay token its row has taken is skipped: the token is claimed in the
        same transaction as the addition, so a failed addition leaves it unclaimed.

        Args:
            entries: The usage, one entry per row.
        """
        if not entries:
            return
        upsert = self._insert(ai_spend)
        upsert = upsert.on_conflict_do_update(
            index_elements=[
                ai_spend.c.scope_kind,
                ai_spend.c.scope_id,
                ai_spend.c.window_kind,
                ai_spend.c.window_start,
            ],
            set_={name: ai_spend.c[name] + upsert.excluded[name] for name in SPEND_COUNTERS},
        )
        # RETURNING says whether the row was inserted on both dialects; ``rowcount`` does not
        # (psycopg reports a row for an insert ON CONFLICT DO NOTHING skipped).
        claim = (
            self._insert(ai_spend_replays)
            .on_conflict_do_nothing()
            .returning(ai_spend_replays.c.token)
        )
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            applied: list[SpendEntry] = []
            for entry in entries:
                if entry.token is not None:
                    claimed = await connection.execute(
                        claim, {"token": entry.token, **spend_key(entry.key)}
                    )
                    if claimed.first() is None:
                        continue
                applied.append(entry)
            if (
                latest := max((e.window_start for e in entries if e.token), default=None)
            ) is not None:
                await connection.execute(old_replays(latest))
            if applied:
                await connection.execute(
                    upsert,
                    [
                        {
                            **spend_key(e.key),
                            **{name: getattr(e, name) for name in SPEND_COUNTERS},
                        }
                        for e in applied
                    ],
                )

    async def get(self, keys: Sequence[SpendKey]) -> dict[SpendKey, SpendEntry]:
        """Read the rows that exist.

        Args:
            keys: The rows.

        Returns:
            Each one found.
        """
        if not keys:
            return {}
        wanted = [tuple(spend_key(key).values()) for key in keys]
        found: dict[SpendKey, SpendEntry] = {}
        async with self.engine.connect() as connection:
            for part in batched(wanted, VECTOR_BATCH, strict=False):
                rows = await connection.execute(
                    select(ai_spend).where(
                        tuple_(
                            ai_spend.c.scope_kind,
                            ai_spend.c.scope_id,
                            ai_spend.c.window_kind,
                            ai_spend.c.window_start,
                        ).in_(part)
                    )
                )
                for row in rows:
                    entry = spend_row(row)
                    found[entry.key] = entry
        return found

    async def since(self, first: date) -> list[SpendEntry]:
        """Read the rows of windows starting on or after a day.

        Args:
            first: The earliest window start.

        Returns:
            The rows, by scope kind, scope ID, window and start.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(
                select(ai_spend)
                .where(ai_spend.c.window_start >= first.isoformat())
                .order_by(
                    ai_spend.c.scope_kind,
                    ai_spend.c.scope_id,
                    ai_spend.c.window_kind,
                    ai_spend.c.window_start,
                )
            )
            return [spend_row(row) for row in rows]
