"""Jobs: queueing, reading, cancelling, running and recovering them."""

from exactdocs.ingestion.use_cases._jobs._execution import StopOnCancel

__all__ = ["StopOnCancel"]
