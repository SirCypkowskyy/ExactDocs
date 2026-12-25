"""Whether anything records searches and jobs."""

from exactdocs.bootstrap.settings import Settings


def is_observed(settings: Settings) -> bool:
    """Tell whether anything records searches and jobs: traces, metrics or both.

    Args:
        settings: The runtime configuration.

    Returns:
        Whether ``EXACTDOCS_TELEMETRY=otlp`` or ``EXACTDOCS_METRICS`` is on.
    """
    return settings.telemetry == "otlp" or settings.metrics
