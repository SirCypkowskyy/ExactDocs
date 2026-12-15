"""The spend ledger's counters become 64-bit and keep their rows (#722)."""

import pytest
from alembic import command
from sqlalchemy import Connection, MetaData, Table, inspect, select, text

from databases import SQL_BACKENDS
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import migrate, open_database
from exactdocs.bootstrap.storage.revisions import alembic_config
from exactdocs.retrieval.constants import SPEND_COUNTERS

BEFORE, AFTER = "e8a3f5c2b917", "38424919f102"
PAST_32_BITS = 3_000_000_000


def _migrate(connection: Connection, action: str, revision: str) -> None:
    config = alembic_config()
    config.attributes["connection"] = connection
    getattr(command, action)(config, revision)


def _counter_types(connection: Connection) -> set[str]:
    return {
        str(c["type"])
        for c in inspect(connection).get_columns("retrieval_ai_spend")
        if c["name"] in SPEND_COUNTERS
    }


def _counters(connection: Connection) -> tuple[int, ...]:
    """The counters of the one ledger row, in ``SPEND_COUNTERS`` order."""
    spend = Table("retrieval_ai_spend", MetaData(), autoload_with=connection)
    return tuple(connection.execute(select(*(spend.c[n] for n in SPEND_COUNTERS))).one())


@pytest.mark.parametrize("backend", SQL_BACKENDS)
async def test_the_ledgers_counters_widen_with_their_rows_and_narrow_on_downgrade(
    backend: str, request: pytest.FixtureRequest
) -> None:
    if backend == "postgres":
        request.getfixturevalue("on_postgres")
    engine = open_database(Settings())
    try:
        await migrate(engine)
        async with engine.begin() as connection:
            await connection.run_sync(_migrate, "downgrade", BEFORE)
            assert await connection.run_sync(_counter_types) == {"INTEGER"}
            await connection.execute(
                text(
                    "INSERT INTO retrieval_ai_spend (scope_kind, scope_id, window_kind,"
                    " window_start, input_tokens, output_tokens, requests, usd_micros, unpriced,"
                    " local_tokens) VALUES"
                    " ('instance', '', 'month', '2026-11-01', 1, 2, 3, 2147483000, 5, 6)"
                )
            )

            await connection.run_sync(_migrate, "upgrade", AFTER)

            assert await connection.run_sync(_counter_types) == {"BIGINT"}
            await connection.execute(
                text(
                    "UPDATE retrieval_ai_spend SET usd_micros = usd_micros + :more,"
                    " input_tokens = input_tokens + :more"
                ),
                {"more": PAST_32_BITS},
            )
            assert await connection.run_sync(_counters) == (
                1 + PAST_32_BITS,
                2,
                3,
                2147483000 + PAST_32_BITS,
                5,
                6,
            )

            await connection.execute(
                text("UPDATE retrieval_ai_spend SET usd_micros = 4, input_tokens = 1")
            )
            await connection.run_sync(_migrate, "downgrade", BEFORE)

            assert await connection.run_sync(_counter_types) == {"INTEGER"}
            assert await connection.run_sync(_counters) == (1, 2, 3, 4, 5, 6)
    finally:
        await engine.dispose()
