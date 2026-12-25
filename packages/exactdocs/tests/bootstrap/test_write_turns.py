"""How long a writing transaction waits for the shared write turn, and holds it (#700).

The turn is SQLite's ``BEGIN IMMEDIATE`` or PostgreSQL's ``WRITE_LOCK``; both are timed where they
are taken (``bootstrap/storage/database``), as histograms and as a span per turn.
PostgreSQL's cases are integration tests (``SQL_BACKENDS``).
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import HistogramDataPoint, InMemoryMetricReader
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

import integration
from databases import SQL_BACKENDS
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import WriteTurnTimeoutError, open_database
from exactdocs.bootstrap.storage.database._engines import _postgres
from exactdocs.bootstrap.storage.write_turns import WriteTurns

HOLD = 0.3
"""How long the first writer keeps the turn in the tests where a second one waits for it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Recorded:
    """Two engines on one database, as two processes see it, recording into memory."""

    first: AsyncEngine
    second: AsyncEngine
    metrics: InMemoryMetricReader
    spans: InMemorySpanExporter
    system: str

    def points(self) -> dict[str, list[HistogramDataPoint]]:
        """The histogram points recorded so far, by metric name."""
        data = self.metrics.get_metrics_data()
        found: dict[str, list[HistogramDataPoint]] = {}
        for resource in data.resource_metrics if data else []:
            for scope in resource.scope_metrics:
                for metric in scope.metrics:
                    found[metric.name] = [
                        p for p in metric.data.data_points if isinstance(p, HistogramDataPoint)
                    ]
        return found

    def turns(self) -> list[ReadableSpan]:
        """The finished write-turn spans."""
        return [s for s in self.spans.get_finished_spans() if s.name == "database.write_turn"]


@pytest.fixture(params=SQL_BACKENDS)
async def recorded(request: pytest.FixtureRequest) -> AsyncIterator[Recorded]:
    """Two engines on an empty database whose write turns are recorded in memory.

    Yields:
        The engines and what they recorded; both are disposed afterwards.
    """
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    reader, exporter = InMemoryMetricReader(), InMemorySpanExporter()
    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(SimpleSpanProcessor(exporter))
    turns = WriteTurns(
        tracer_provider=tracer_provider, meter_provider=MeterProvider(metric_readers=[reader])
    )
    first = open_database(Settings(), turns=turns)
    second = open_database(Settings(), turns=turns)
    try:
        yield Recorded(
            first=first,
            second=second,
            metrics=reader,
            spans=exporter,
            system="postgresql" if request.param == "postgres" else "sqlite",
        )
    finally:
        await first.dispose()
        await second.dispose()


def _seconds(span: ReadableSpan, which: str) -> float:
    value = (span.attributes or {})[f"exactdocs.write_turn.{which}"]
    assert isinstance(value, float)
    return value


async def _write(engine: AsyncEngine, hold: float = 0) -> None:
    async with engine.execution_options(begin_immediate=True).begin() as connection:
        await connection.execute(text("SELECT 1"))
        await asyncio.sleep(hold)


async def test_a_writing_transaction_records_its_wait_and_its_hold(recorded: Recorded) -> None:
    await _write(recorded.first, hold=0.05)

    points = recorded.points()
    [wait] = points["exactdocs.write_turn.wait"]
    [hold] = points["exactdocs.write_turn.hold"]
    assert (wait.count, hold.count) == (1, 1)
    assert dict(wait.attributes or {}) == {"db.system.name": recorded.system}
    assert dict(hold.attributes or {}) == {"db.system.name": recorded.system}
    assert hold.sum >= 0.05
    [span] = recorded.turns()
    attributes = dict(span.attributes or {})
    assert attributes["db.system.name"] == recorded.system
    assert attributes["exactdocs.write_turn.hold"] == pytest.approx(hold.sum)
    assert attributes["exactdocs.write_turn.wait"] == pytest.approx(wait.sum)


async def test_a_transaction_that_does_not_ask_for_the_turn_records_nothing(
    recorded: Recorded,
) -> None:
    async with recorded.first.begin() as connection:
        await connection.execute(text("SELECT 1"))
    async with recorded.first.connect() as connection:
        await connection.execute(text("SELECT 1"))

    assert recorded.points() == {}
    assert recorded.turns() == []


async def test_a_writer_behind_another_records_the_wait_for_its_turn(recorded: Recorded) -> None:
    holder = asyncio.create_task(_write(recorded.first, hold=HOLD))
    await asyncio.sleep(0.1)  # the first writer holds the turn
    await _write(recorded.second)
    await holder

    first, second = sorted(recorded.turns(), key=lambda s: s.start_time or 0)
    assert _seconds(second, "wait") >= HOLD - 0.15  # it asked 0.1 s after the first took the turn
    assert _seconds(first, "wait") < 0.1
    assert _seconds(first, "hold") >= HOLD


async def test_a_rolled_back_transaction_ends_its_hold(recorded: Recorded) -> None:
    async with recorded.first.connect() as connection:
        await connection.execution_options(begin_immediate=True)
        transaction = await connection.begin()
        await connection.execute(text("SELECT 1"))
        await transaction.rollback()
    await _write(recorded.first)  # the same pooled connection takes the turn again

    assert recorded.points()["exactdocs.write_turn.hold"][0].count == 2
    assert len(recorded.turns()) == 2


async def test_a_turn_is_a_child_of_the_span_that_asked_for_it(recorded: Recorded) -> None:
    tracer = TracerProvider()
    tracer.add_span_processor(SimpleSpanProcessor(recorded.spans))
    with tracer.get_tracer("test").start_as_current_span("import") as parent:
        await _write(recorded.first)

    [span] = recorded.turns()
    assert span.parent is not None
    assert span.parent.span_id == parent.get_span_context().span_id


class _LostError(Exception):
    """What a transaction raises after its connection was invalidated on SQLite."""


async def _lose_the_connection(recorded: Recorded, *, immediate: bool) -> None:
    """Lose the first engine's connection inside a transaction, as a server crash would.

    On PostgreSQL another session kills the backend, so the next statement fails with the driver's
    error; on SQLite the connection is invalidated and the block raises ``_LostError``.
    """
    engine = recorded.first.execution_options(begin_immediate=immediate)
    async with engine.begin() as connection:
        if recorded.system == "postgresql":
            pid = await connection.scalar(text("SELECT pg_backend_pid()"))
            async with recorded.second.begin() as killer:
                await killer.execute(text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid})
            await connection.execute(text("SELECT 1"))
        else:
            await connection.invalidate()
            raise _LostError


@pytest.mark.parametrize("immediate", [True, False], ids=["turn", "no turn"])
async def test_a_connection_lost_inside_a_transaction_raises_the_original_error(
    recorded: Recorded, immediate: bool
) -> None:
    # Reading the lost connection's ``info`` at rollback reconnected and raised
    # PendingRollbackError instead, which hid a dead server from the code that retries it.
    expected = DBAPIError if recorded.system == "postgresql" else _LostError
    with pytest.raises(expected) as raised:
        await _lose_the_connection(recorded, immediate=immediate)

    if isinstance(raised.value, DBAPIError):
        assert raised.value.connection_invalidated
    await _write(recorded.first)  # the engine takes the turn again
    turns = recorded.turns()
    assert [t.status.is_ok for t in turns] == ([False, True] if immediate else [True])


@integration.POSTGRES
@pytest.mark.usefixtures("on_postgres")
async def test_a_turn_that_times_out_records_its_wait_with_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only PostgreSQL's wait is short enough to run out in a test (SQLite waits 30 s).
    monkeypatch.setattr(_postgres, "WRITE_LOCK_TIMEOUT_MS", 200)
    reader = InMemoryMetricReader()
    turns = WriteTurns(meter_provider=MeterProvider(metric_readers=[reader]))
    first = open_database(Settings(), turns=turns)
    second = open_database(Settings(), turns=turns)
    try:
        async with first.execution_options(begin_immediate=True).begin() as holder:
            await holder.execute(text("SELECT 1"))
            with pytest.raises(WriteTurnTimeoutError):
                await _write(second)
    finally:
        await first.dispose()
        await second.dispose()

    data = reader.get_metrics_data()
    assert data is not None
    waits = {
        tuple(sorted((p.attributes or {}).items())): p
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
        if metric.name == "exactdocs.write_turn.wait"
        for p in metric.data.data_points
        if isinstance(p, HistogramDataPoint)
    }
    timed_out = waits[("db.system.name", "postgresql"), ("error.type", "WriteTurnTimeoutError")]
    assert timed_out.count == 1
    assert timed_out.sum >= 0.2
