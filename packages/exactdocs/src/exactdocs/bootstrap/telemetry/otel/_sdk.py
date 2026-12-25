"""The global tracer and meter providers, set up once per process."""

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from exactdocs import __version__
from exactdocs.bootstrap.telemetry.constants import SERVICE_NAME
from exactdocs.bootstrap.telemetry.otel._collector import collector_reach, exports
from exactdocs.bootstrap.telemetry.otel._exporter import ScrubbingExporter
from exactdocs.bootstrap.telemetry.otel._scrubbing import scrub, without_prompts
from exactdocs_kernel import OutboundNetwork


def configure_sdk(
    *, otlp: bool, prometheus: bool, record_query_text: bool, network: OutboundNetwork | None = None
) -> bool:
    """Set up the global tracer and meter providers, their exporters and readers, once per process.

    Args:
        otlp: Export traces (and metrics, when an endpoint is named for them) over OTLP/HTTP.
        prometheus: Collect metrics for ``/metrics`` with a Prometheus reader.
        record_query_text: Keep query text and exception messages in spans (the operator opted
            in); scrubbed otherwise.
        network: The outbound proxy, NO_PROXY and CA bundle the exporters use; direct with the
            system's trust when None.

    Returns:
        Whether the providers were set up (``False``: this process already has an SDK tracer or
        meter provider, which OpenTelemetry does not let anyone replace).
    """
    if not isinstance(trace.get_tracer_provider(), trace.ProxyTracerProvider) or isinstance(
        metrics.get_meter_provider(), MeterProvider
    ):
        return False
    resource = _resource()
    readers: list[MetricReader] = []
    if otlp:
        tracer_provider = TracerProvider(resource=resource)
        if exports("TRACES"):
            exporter = OTLPSpanExporter(**collector_reach("TRACES", network or OutboundNetwork()))
            tracer_provider.add_span_processor(
                BatchSpanProcessor(
                    ScrubbingExporter(
                        exporter, scrubber=without_prompts if record_query_text else scrub
                    )
                )
            )
        trace.set_tracer_provider(tracer_provider)
        if exports("METRICS"):
            metric_exporter = OTLPMetricExporter(
                **collector_reach("METRICS", network or OutboundNetwork())
            )
            readers.append(PeriodicExportingMetricReader(metric_exporter))
    if prometheus:
        readers.append(PrometheusMetricReader())
    if readers:
        metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=readers))
    return True


def _resource() -> Resource:
    """Name the service ``exactdocs`` unless ``OTEL_SERVICE_NAME`` or the resource attributes do.

    Returns:
        The resource every span and metric carries.
    """
    detected = Resource.create({"service.version": __version__})
    if str(detected.attributes.get("service.name", "")).startswith("unknown_service"):
        detected = detected.merge(Resource({"service.name": SERVICE_NAME}))
    return detected
