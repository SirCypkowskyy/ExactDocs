"""Traces and metrics: OTLP variables, what is redacted, and the job and write-turn metrics."""

from typing import Final

from exactdocs.bootstrap.constants._serving import PROBE_PATHS

SERVICE_NAME: Final[str] = "exactdocs"
"""``service.name`` of the exported telemetry, unless ``OTEL_SERVICE_NAME`` names another."""
CERTIFICATE_VARIABLE: Final[str] = "OTEL_EXPORTER_OTLP_CERTIFICATE"
"""The standard variable naming the CA file of the collector's TLS; when set, it wins over the
outbound CA bundle (#538)."""
OTLP_ENDPOINT_VARIABLE: Final[str] = "OTEL_EXPORTER_OTLP_ENDPOINT"
"""The collector for every signal; ``OTEL_EXPORTER_OTLP_<SIGNAL>_ENDPOINT`` names one per signal.
With neither set, that signal is not exported (there is no default collector).
"""
EXPORTER_VARIABLE: Final[str] = "OTEL_{}_EXPORTER"
"""``OTEL_TRACES_EXPORTER`` / ``OTEL_METRICS_EXPORTER``: ``none`` turns that signal off."""
QUERY_TEXT_PARAMETERS: Final[frozenset[str]] = frozenset({"q", "query", "libraryName", "url"})
"""URL query parameters whose value is search input (or a repository URL that may carry a token):
redacted from request spans unless the operator opted in to query text.
"""
PROMPT_SPAN_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
        "gen_ai.tool.call.arguments",
        "gen_ai.tool.call.result",
        # pydantic-ai's older attribute names (instrumentation version 2) and its agent run's
        # message history and output: the same text under other keys.
        "tool_arguments",
        "tool_response",
        "pydantic_ai.all_messages",
        "final_result",
    }
)
"""What a model was sent and answered, and what an agent's tools were called with and returned
(pydantic-ai's instrumentation): always left out, even with the query text opted in.
``include_content=False`` is the first guard, this the second (docs/decisions/ai-retrieval/cost.md,
*Telemetry*)."""
GEN_AI_PREFIX: Final[str] = "gen_ai."
"""OpenTelemetry's generative AI attributes: any ``gen_ai.<...>.messages`` one is a prompt too."""
MESSAGES_SUFFIX: Final[str] = ".messages"
"""The end of a ``gen_ai`` attribute that holds messages (``gen_ai.input.messages``)."""
SCRUBBED_SPAN_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {"enduser.id", "enduser.scope", *PROMPT_SPAN_ATTRIBUTES}
)
"""Who called (FastMCP puts the token's client ID and scopes on every MCP span), left out unless
the operator opted in, like the query text they would tie to a person; and the prompts, always.
"""
SCRUBBED_EXCEPTION_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {"exception.message", "exception.stacktrace"}
)
"""Left out of exception events unless the operator opted in: they can quote the input."""
REDACTED: Final[str] = "REDACTED"
"""What a redacted URL query value is replaced with."""
URL_QUERY_ATTRIBUTE: Final[str] = "url.query"
"""The request span attribute with the URL's query string (OpenTelemetry semantic conventions)."""
SDK_MODULE: Final[str] = "exactdocs.bootstrap.telemetry.otel"
"""The module that sets up the OpenTelemetry SDK, loaded only when telemetry or metrics are on."""
JOB_TRACER_NAME: Final[str] = "exactdocs.ingestion"
"""OpenTelemetry instrumentation scope of the job spans and metrics."""
METRICS_PATH: Final[str] = "/metrics"
"""Where Prometheus scrapes the metrics, with ``EXACTDOCS_METRICS`` on (404 otherwise)."""
UNTRACED_PATHS: Final[frozenset[str]] = PROBE_PATHS | {METRICS_PATH}
"""Requests that get no span and count in no request metric: the probes and the scrapes, which
poll on a timer and would drown what users do.
"""
JOB_DURATION_METRIC: Final[str] = "exactdocs.job.duration"
"""Histogram of how long each job ran, by kind (``import``, ``refresh``: a branch sync...)."""
JOB_KIND_ATTRIBUTE: Final[str] = "exactdocs.job.kind"
"""The attribute naming a job's kind on its span and its metric."""
ERROR_TYPE_ATTRIBUTE: Final[str] = "error.type"
"""The metric attribute naming the exception class of a failed job (semantic conventions)."""
JOB_DURATION_BUCKETS: Final[tuple[float, ...]] = (
    0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600, 1800, 3600,
)  # fmt: skip
"""Bucket bounds of the job duration histogram, in seconds: from a no-op sync to a large import."""
WRITE_TURN_SCOPE: Final[str] = "exactdocs.database"
"""OpenTelemetry instrumentation scope of the write-turn spans and metrics (#700)."""
WRITE_TURN_SPAN: Final[str] = "database.write_turn"
"""The span of one writing transaction's turn: from asking for it to its commit or rollback."""
WRITE_TURN_WAIT_METRIC: Final[str] = "exactdocs.write_turn.wait"
"""Histogram of how long a writing transaction waited for the write turn (``BEGIN IMMEDIATE`` on
SQLite, ``WRITE_LOCK`` on PostgreSQL); also the span attribute holding that wait, in seconds."""
WRITE_TURN_HOLD_METRIC: Final[str] = "exactdocs.write_turn.hold"
"""Histogram of how long a writing transaction held the write turn, from taking it to asking for
its commit or rollback; also the span attribute holding that time, in seconds."""
DB_SYSTEM_ATTRIBUTE: Final[str] = "db.system.name"
"""The attribute naming the database (``sqlite``, ``postgresql``: semantic conventions)."""
WRITE_TURN_BUCKETS: Final[tuple[float, ...]] = (
    0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30,
)  # fmt: skip
"""Bucket bounds of the write-turn histograms, in seconds: up to the 30 s a turn may wait."""
