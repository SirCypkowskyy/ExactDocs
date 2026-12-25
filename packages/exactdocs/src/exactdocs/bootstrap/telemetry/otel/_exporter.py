"""The exporter every span passes on its way out."""

from collections.abc import Callable, Sequence

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from exactdocs.bootstrap.telemetry.otel._scrubbing import scrub


class ScrubbingExporter(SpanExporter):
    """Hands spans to the OTLP exporter only once they are scrubbed."""

    def __init__(
        self, exporter: SpanExporter, *, scrubber: Callable[[ReadableSpan], ReadableSpan] = scrub
    ) -> None:
        """Wrap the exporter.

        Args:
            exporter: Where the scrubbed spans go.
            scrubber: ``scrub`` (everything), or ``without_prompts`` when the operator opted in to
                the query text.
        """
        self._exporter = exporter
        self._scrubber = scrubber

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export the scrubbed copies.

        Args:
            spans: Finished spans.

        Returns:
            What the OTLP exporter returned.
        """
        return self._exporter.export([self._scrubber(span) for span in spans])

    def shutdown(self) -> None:
        """Shut the OTLP exporter down."""
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        """Flush the OTLP exporter.

        Args:
            timeout_millis: How long to wait at most.

        Returns:
            Whether it flushed in time.
        """
        return self._exporter.force_flush(timeout_millis)
