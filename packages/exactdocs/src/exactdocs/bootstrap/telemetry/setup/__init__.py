"""Telemetry (OPS-01): traces to a collector, metrics for Prometheus; off by default.

``EXACTDOCS_TELEMETRY=otlp`` exports to the operator's collector; ``EXACTDOCS_METRICS`` serves
``/metrics`` for Prometheus. Only the OpenTelemetry *API* is imported here, which records nothing
until an SDK is set up. The SDK (``bootstrap/telemetry/otel/``) is loaded by
``start_telemetry`` when the operator turned either on, never otherwise: a default process has no
SDK, no provider, no exporter and no ``/metrics``.

- ``_app``: the SDK, ``/metrics``, and the paths that are not traced.
- ``_searches``, ``_jobs``, ``_job_handler``: what records searches, reads and jobs, if
  ``_observed`` says anything does.
"""

from exactdocs.bootstrap.telemetry.setup._app import (
    build_metrics_router,
    is_untraced,
    start_telemetry,
)
from exactdocs.bootstrap.telemetry.setup._job_handler import TracedJobHandler
from exactdocs.bootstrap.telemetry.setup._jobs import traced_job, traced_jobs
from exactdocs.bootstrap.telemetry.setup._searches import agent_reads, search_tracer

__all__ = [
    "TracedJobHandler",
    "agent_reads",
    "build_metrics_router",
    "is_untraced",
    "search_tracer",
    "start_telemetry",
    "traced_job",
    "traced_jobs",
]
