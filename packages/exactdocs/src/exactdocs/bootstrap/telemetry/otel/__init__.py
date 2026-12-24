"""The OpenTelemetry SDK behind ``EXACTDOCS_TELEMETRY=otlp`` and ``EXACTDOCS_METRICS``.

It is loaded only when one of them is on. OTLP: traces (and metrics) go over OTLP/HTTP to the
collector the standard ``OTEL_EXPORTER_OTLP_*`` variables name, and nowhere when none is named;
nothing is written to the console (stdout belongs to stdio MCP). Unless the operator opted in to
query text, every span is scrubbed on its way out: the query-text values of ``url.query``, and
exception messages and stack traces, which can quote the input (a pydantic ``ValidationError`` names
its ``input_value``).

Prometheus: one more metric reader on the same meter provider, which sends nothing; ``/metrics``
renders what it collects (``exposition``) when Prometheus asks.

The exporters reach the collector through the outbound settings (#538): a ``requests`` session
that reads no proxy variable, with the outbound proxy unless ``NO_PROXY`` lists the collector,
and the CA bundle unless ``OTEL_EXPORTER_OTLP_CERTIFICATE`` names another one.

- ``_sdk``: the providers, set up once. ``_collector``: where a signal goes, and how.
- ``_exporter``, ``_scrubbing``: what every span passes on its way out.
- ``_exposition``: the metrics as Prometheus reads them.
"""

from exactdocs.bootstrap.telemetry.otel._collector import exports
from exactdocs.bootstrap.telemetry.otel._exporter import ScrubbingExporter
from exactdocs.bootstrap.telemetry.otel._exposition import exposition
from exactdocs.bootstrap.telemetry.otel._scrubbing import (
    is_prompt,
    redact_query,
    scrub,
    without_prompts,
)
from exactdocs.bootstrap.telemetry.otel._sdk import configure_sdk

__all__ = [
    "ScrubbingExporter",
    "configure_sdk",
    "exports",
    "exposition",
    "is_prompt",
    "redact_query",
    "scrub",
    "without_prompts",
]
