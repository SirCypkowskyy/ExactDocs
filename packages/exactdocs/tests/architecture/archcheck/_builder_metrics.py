"""Inputs to one builder."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class BuilderMetrics:
    """Inputs to one builder."""

    inputs: int
    """Signature width excluding the method receiver."""
    origins: list[str]
    """Resolved modules used by the builder."""
