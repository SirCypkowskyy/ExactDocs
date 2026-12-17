"""Dependencies between domains."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class DomainMetrics:
    """Dependencies between domains."""

    imports: list[str]
    """Other domains imported directly."""
    incoming: int
    """Distinct consumers."""
    outgoing: int
    """Distinct providers."""
