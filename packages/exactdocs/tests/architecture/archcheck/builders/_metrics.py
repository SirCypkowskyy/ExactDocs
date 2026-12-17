"""Inputs to one builder."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class BuilderMetrics:
    """Inputs to one builder."""

    inputs: int
    """Signature width excluding the method receiver."""
    origins: list[str]
    """Resolved modules the builder names itself."""
    expanded_origins: list[str]
    """The same, with those of the helpers it reaches in its own module."""
