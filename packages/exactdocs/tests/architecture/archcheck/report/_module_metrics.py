"""Size and first-party dependencies of one source file."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ModuleMetrics:
    """Size and first-party dependencies of one source file."""

    path: str
    """Repository-relative file."""
    lines: int
    """Physical lines."""
    direct: list[str]
    """Direct import destinations."""
    resolved: list[str]
    """Defining modules after following re-exports."""
    direct_in: int
    """Number of direct importers."""
    direct_out: int
    """Number of direct dependencies."""
    resolved_in: int
    """Number of resolved importers."""
    resolved_out: int
    """Number of resolved dependencies."""
