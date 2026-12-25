"""``Snapshot``: one caller's resource list, kept for a while."""

from dataclasses import dataclass

from fastmcp.resources import Resource


@dataclass(frozen=True, slots=True, kw_only=True)
class Snapshot:
    """One caller's built resource list."""

    expires: float
    """When it goes stale (``time.monotonic``)."""
    libraries: tuple[str, ...]
    """The live visible default libraries when this snapshot was built."""
    resources: list[Resource]
    """The listed articles, sorted by URI."""
    truncated: bool
    """Whether the cap cut the list."""
