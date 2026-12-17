"""How long writing transactions wait for the shared write turn, and hold it (#700).

A transaction that asks for ``begin_immediate`` takes the database's one write turn: SQLite's
``BEGIN IMMEDIATE``, PostgreSQL's ``WRITE_LOCK`` (``bootstrap/storage/database.py``).
``WriteTurns`` takes it for the engine's ``begin`` event and times it:

- the wait, from asking for the turn to holding it, in the ``exactdocs.write_turn.wait``
  histogram (with ``error.type`` when the turn was not given: ``WriteTurnTimeoutError`` on
  PostgreSQL, ``OperationalError`` on SQLite, whose ``busy_timeout`` ran out);
- the hold, from holding it to asking for the commit or rollback, in
  ``exactdocs.write_turn.hold``. The commit itself is not counted: SQLAlchemy has no event after
  it. A writer behind it waits for it all the same, so its wait counts it. A commit that then
  fails is not seen either: its turn's span is not marked failed.

Each turn is also a ``database.write_turn`` span, a child of the span that asked for it (an
import job's, a request's), carrying both times as attributes. Both go to the global providers
unless given others: without an SDK (telemetry off) the API records nothing, and a turn costs a
few clock reads. The attributes only name the database (``db.system.name``), never a library.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from time import perf_counter
from weakref import WeakKeyDictionary

from opentelemetry import metrics, trace
from opentelemetry.trace import StatusCode
from sqlalchemy import Connection, event
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.storage.constants import (
    DB_SYSTEM_ATTRIBUTE,
    WRITE_TURN_BUCKETS,
    WRITE_TURN_HOLD_METRIC,
    WRITE_TURN_SCOPE,
    WRITE_TURN_SPAN,
    WRITE_TURN_WAIT_METRIC,
)
from exactdocs.bootstrap.telemetry.constants import ERROR_TYPE_ATTRIBUTE

type Statements = Callable[[Connection], None]
"""What a ``begin`` listener runs on the connection whose transaction begins."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _HeldTurn:
    """A turn a transaction holds, kept by ``WriteTurns`` until the transaction ends."""

    span: trace.Span
    """The turn's span, ended with the transaction."""
    held_at: float
    """When the turn was taken (``perf_counter``)."""
    labels: dict[str, str]
    """The hold's metric attributes."""


@dataclass(frozen=True, slots=True, kw_only=True)
class WriteTurns:
    """Times every write turn of the engines it listens to, in spans and two histograms."""

    tracer_provider: trace.TracerProvider | None = None
    """Where the spans go; ``None``: the global provider (what ``start_telemetry`` set up)."""
    meter_provider: metrics.MeterProvider | None = None
    """Where the times go; ``None``: the global provider (what ``start_telemetry`` set up)."""
    _tracer: trace.Tracer = field(init=False, repr=False)
    """The tracer, created once: a proxy until ``start_telemetry`` sets the global provider."""
    _wait: metrics.Histogram = field(init=False, repr=False)
    """How long each turn was waited for."""
    _hold: metrics.Histogram = field(init=False, repr=False)
    """How long each turn was held."""
    _held: WeakKeyDictionary[Connection, _HeldTurn] = field(
        init=False, repr=False, default_factory=WeakKeyDictionary
    )
    """The turns held now, by connection. Not in ``Connection.info``: reading that of a connection
    invalidated mid-transaction (a server that went away) reconnects, and at rollback the
    ``PendingRollbackError`` it raises would replace the driver's error."""

    def __post_init__(self) -> None:
        """Create the tracer and the histograms."""
        meter = metrics.get_meter(WRITE_TURN_SCOPE, meter_provider=self.meter_provider)
        wait = meter.create_histogram(
            WRITE_TURN_WAIT_METRIC,
            unit="s",
            description="How long writing transactions waited for the database's write turn.",
            explicit_bucket_boundaries_advisory=list(WRITE_TURN_BUCKETS),
        )
        hold = meter.create_histogram(
            WRITE_TURN_HOLD_METRIC,
            unit="s",
            description="How long writing transactions held the database's write turn.",
            explicit_bucket_boundaries_advisory=list(WRITE_TURN_BUCKETS),
        )
        tracer = trace.get_tracer(WRITE_TURN_SCOPE, tracer_provider=self.tracer_provider)
        object.__setattr__(self, "_tracer", tracer)  # frozen: set once, here
        object.__setattr__(self, "_wait", wait)
        object.__setattr__(self, "_hold", hold)

    def listen(self, engine: AsyncEngine, *, take: Statements, other: Statements) -> None:
        """Begin the engine's transactions: timed through ``take`` when they ask for the turn.

        Args:
            engine: The engine.
            take: Takes the turn for a transaction that asks for ``begin_immediate``; it raises
                when the turn is not given.
            other: Begins any other transaction.
        """

        def begin(connection: Connection) -> None:
            """Begin the connection's transaction, taking the turn when it asks for it.

            Args:
                connection: The connection whose transaction begins.
            """
            if connection.get_execution_options().get("begin_immediate", False):
                self.take(connection, take)
            else:
                other(connection)

        sync = engine.sync_engine
        # A closure: SQLAlchemy also keeps a weak reference to a listener, which a slotted
        # dataclass instance cannot have.
        event.listen(sync, "begin", begin)
        event.listen(sync, "commit", self.release)
        event.listen(sync, "rollback", self.release)

    def take(self, connection: Connection, take: Statements) -> None:
        """Take the turn through ``take``, timing the wait, and keep it on the connection.

        Args:
            connection: The connection whose transaction begins.
            take: Takes the turn. Whatever it raises is raised again, once the wait is
                recorded with its type.
        """
        labels = {DB_SYSTEM_ATTRIBUTE: connection.dialect.name}
        span = self._tracer.start_span(WRITE_TURN_SPAN, attributes=labels)
        asked = perf_counter()
        try:
            take(connection)
        except BaseException as error:
            waited = perf_counter() - asked
            failed = {**labels, ERROR_TYPE_ATTRIBUTE: type(error).__qualname__}
            self._wait.record(waited, failed)
            span.set_attributes({WRITE_TURN_WAIT_METRIC: waited, **failed})
            span.set_status(StatusCode.ERROR)
            span.end()
            raise
        held_at = perf_counter()
        waited = held_at - asked
        self._wait.record(waited, labels)
        span.set_attribute(WRITE_TURN_WAIT_METRIC, waited)
        self._held[connection] = _HeldTurn(span=span, held_at=held_at, labels=labels)

    def release(self, connection: Connection) -> None:
        """End the turn the connection's transaction held, if it took one, timing the hold.

        It runs on every commit and rollback, those of a connection invalidated mid-transaction
        included, so it reads nothing of the connection but whether it was invalidated: the turn
        then ended with the connection, and its span is marked failed.

        Args:
            connection: The connection whose transaction commits or rolls back.
        """
        turn = self._held.pop(connection, None)
        if turn is None:
            return
        held = perf_counter() - turn.held_at
        self._hold.record(held, turn.labels)
        turn.span.set_attribute(WRITE_TURN_HOLD_METRIC, held)
        if connection.invalidated:
            turn.span.set_status(StatusCode.ERROR, "the connection was lost")
        turn.span.end()
