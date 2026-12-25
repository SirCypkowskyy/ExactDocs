"""Which job handlers are traced and timed."""

from collections.abc import Callable, Mapping

from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.telemetry.setup._job_handler import TracedJobHandler
from exactdocs.bootstrap.telemetry.setup._observed import is_observed
from exactdocs.ingestion.ports.driven import JobHandler, JobKind


def traced_jobs(
    settings: Settings, handlers: Mapping[JobKind, JobHandler]
) -> Mapping[JobKind, JobHandler]:
    """Give every job (import, refresh i.e. sync, collect...) a span and a duration, if observed.

    That is when telemetry or metrics are on.

    Args:
        settings: The runtime configuration.
        handlers: What runs each job kind.

    Returns:
        The handlers, each wrapped when telemetry or metrics are on; as given otherwise.
    """
    if not is_observed(settings):
        return handlers
    return {kind: TracedJobHandler(kind=kind, handler=h) for kind, h in handlers.items()}


def traced_job(settings: Settings) -> Callable[[JobKind, JobHandler], JobHandler]:
    """Give a handler the ingestion module adds itself (``push``) a span and a duration.

    That is when telemetry or metrics are on, as ``traced_jobs`` does for the given handlers.

    Args:
        settings: The runtime configuration.

    Returns:
        What wraps one handler; it returns the handler as given when nothing is observed.
    """
    if not is_observed(settings):
        return _as_given
    return _traced


def _as_given(kind: JobKind, handler: JobHandler) -> JobHandler:
    """Return the handler unchanged.

    Args:
        kind: The job kind it runs.
        handler: What runs the job.

    Returns:
        ``handler``.
    """
    del kind
    return handler


def _traced(kind: JobKind, handler: JobHandler) -> JobHandler:
    """Wrap the handler in a span and a duration.

    Args:
        kind: The job kind it runs.
        handler: What runs the job.

    Returns:
        The traced handler.
    """
    return TracedJobHandler(kind=kind, handler=handler)
