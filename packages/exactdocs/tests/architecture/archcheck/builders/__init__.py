"""Builder rules: how many inputs a builder takes and what its result looks like."""

from archcheck.builders._builders import builders
from archcheck.builders._metrics import BuilderMetrics

__all__ = ["BuilderMetrics", "builders"]
