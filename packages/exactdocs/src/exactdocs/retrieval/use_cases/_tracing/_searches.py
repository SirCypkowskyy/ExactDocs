"""A search tracer that records nothing, including fallbacks."""

from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from exactdocs.retrieval.ports.driven import SearchSpan
from exactdocs.retrieval.use_cases._tracing._span import UntracedSpan


@dataclass(frozen=True, slots=True, kw_only=True)
class UntracedSearches:
    """Implements ``ports.driven.SearchTracer`` by recording nothing (telemetry is off)."""

    def span(
        self, name: str, *, mode: str, query: str | None = None, **attributes: str | None
    ) -> AbstractContextManager[SearchSpan]:
        """Open nothing.

        Args:
            name: The search, or the search and its stage after a dot.
            mode: The retrieval mode the search runs in.
            query: The query text.
            attributes: Further labels.

        Returns:
            A context manager that does nothing.
        """
        del name, mode, query, attributes
        return nullcontext(UntracedSpan())

    def fallback(self, *, mode: str, reason: str) -> None:
        """Count nothing.

        Args:
            mode: The mode that answered.
            reason: Why it did.
        """
        del mode, reason

    def cache_hit(self, *, cache: str, mode: str) -> None:
        """Count nothing.

        Args:
            cache: Which cache.
            mode: The mode that answered.
        """
        del cache, mode
