"""What records searches and the agentic explorer's reads."""

from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.telemetry.setup._observed import is_observed
from exactdocs.retrieval.adapters.driven.opentelemetry import (
    OpenTelemetryAgentReads,
    OpenTelemetrySearchTracer,
)
from exactdocs.retrieval.ports.driven import AgentReads, SearchTracer


def search_tracer(settings: Settings) -> SearchTracer | None:
    """Return what records search spans and durations when telemetry or metrics are on.

    Args:
        settings: The runtime configuration.

    Returns:
        The OpenTelemetry tracer, or ``None`` (nothing is recorded) when both are off.
    """
    if not is_observed(settings):
        return None
    return OpenTelemetrySearchTracer(record_query_text=settings.telemetry_query_text)


def agent_reads(settings: Settings) -> AgentReads | None:
    """Return what records the agentic explorer's reads in the trace when telemetry is on.

    Args:
        settings: The runtime configuration.

    Returns:
        The span-event recorder, or ``None`` (nothing is recorded) when both are off.
    """
    if not is_observed(settings):
        return None
    return OpenTelemetryAgentReads()
