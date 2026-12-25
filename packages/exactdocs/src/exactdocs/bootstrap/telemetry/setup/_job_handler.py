"""A job handler inside a span, and timed."""

from dataclasses import dataclass, field
from time import perf_counter

from opentelemetry import metrics, trace

from exactdocs.bootstrap.telemetry.constants import (
    ERROR_TYPE_ATTRIBUTE,
    JOB_DURATION_BUCKETS,
    JOB_DURATION_METRIC,
    JOB_KIND_ATTRIBUTE,
    JOB_TRACER_NAME,
)
from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports.driven import JobHandler, JobKind, JobProgress


@dataclass(frozen=True, slots=True, kw_only=True)
class TracedJobHandler:
    """Implements ingestion's ``JobHandler``: the handler, inside a span and timed.

    The span is ``ingestion.<kind>``, the histogram ``exactdocs.job.duration``. The span names
    the job, library and version; a failure is recorded on it by the API. The metric names only
    the kind, and the exception class when the job failed: a library name
    could be private, and it would make a series per library.
    """

    kind: JobKind
    """The job kind the handler runs: ``import``, ``refresh`` (a branch sync), ``collect``..."""
    handler: JobHandler
    """What runs the job."""
    provider: trace.TracerProvider | None = None
    """Where the spans go; ``None``: the global provider (what ``start_telemetry`` set up)."""
    meter_provider: metrics.MeterProvider | None = None
    """Where the durations go; ``None``: the global provider (what ``start_telemetry`` set up)."""
    _duration: metrics.Histogram = field(init=False, repr=False)
    """The histogram, created once: a proxy until ``start_telemetry`` sets the global provider."""

    def __post_init__(self) -> None:
        """Create the histogram."""
        meter = metrics.get_meter(JOB_TRACER_NAME, meter_provider=self.meter_provider)
        duration = meter.create_histogram(
            JOB_DURATION_METRIC,
            unit="s",
            description="How long ExactDocs jobs (imports, syncs...) ran.",
            explicit_bucket_boundaries_advisory=list(JOB_DURATION_BUCKETS),
        )
        object.__setattr__(self, "_duration", duration)  # frozen: set once, here

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Run the job inside its span, and record how long it ran.

        Args:
            job: The job to run.
            progress: Where the job reports how far it got.
        """
        attributes = {
            "exactdocs.job.id": job.id,
            JOB_KIND_ATTRIBUTE: self.kind,
            "exactdocs.library": job.library,
        }
        if job.version is not None:
            attributes["exactdocs.version"] = job.version
        labels = {JOB_KIND_ATTRIBUTE: str(self.kind)}
        started = perf_counter()
        try:
            tracer = trace.get_tracer(JOB_TRACER_NAME, tracer_provider=self.provider)
            with tracer.start_as_current_span(f"ingestion.{self.kind}", attributes=attributes):
                await self.handler(job, progress)
        except BaseException as error:
            labels[ERROR_TYPE_ATTRIBUTE] = type(error).__qualname__
            raise
        finally:
            self._duration.record(max(0.0, perf_counter() - started), labels)
