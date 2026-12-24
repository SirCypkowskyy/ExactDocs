"""Liveness and readiness probes for orchestrators, and the Host check that lets them through.

``/healthz`` (alias ``/api/health``) answers while the event loop runs; it gives the database at
most ``LIVENESS_DATABASE_SECONDS`` for its details (schema, search index and engine). ``/readyz``
answers 200 only when the database file exists, answers, and is at this build's schema revision.
Neither connects to a missing database file: SQLite would create an empty one.

Each probe asks the database in a task of its own and waits for it no longer than its budget
(#298). Cancelling the check instead would not work: SQLAlchemy then closes the connection by
waiting, shielded from the cancellation, for the driver, which first finishes the statement. A
check the probe stopped waiting for runs to its end, and the next probe waits for it rather than
starting another: however often it is called, each probe holds at most one connection. When the
app stops, ``Probes.settle`` waits for those checks before the engine is disposed, so none is
left holding a connection of a discarded pool (#291), unless its statement is stuck in the
driver's thread: shutdown waits for that at most twice ``PROBE_SETTLE_SECONDS``, then gives up.

- ``_app``: what the app adds, the probes' routes and the Host check.
- ``_one_check``, ``_probes``: one check at a time within its budget, and settling them.
- ``_database``: what the probes ask the database.
- ``_alive``, ``_health``, ``_readiness``: the answers. ``_host``: what the Host check calls.
"""

from exactdocs.bootstrap.serving.probes._alive import Alive
from exactdocs.bootstrap.serving.probes._app import ProbeAwareHostCheck, build_probes
from exactdocs.bootstrap.serving.probes._health import Health
from exactdocs.bootstrap.serving.probes._one_check import OneCheckAtATime
from exactdocs.bootstrap.serving.probes._probes import Probes
from exactdocs.bootstrap.serving.probes._readiness import Readiness

__all__ = [
    "Alive",
    "Health",
    "OneCheckAtATime",
    "ProbeAwareHostCheck",
    "Probes",
    "Readiness",
    "build_probes",
]
