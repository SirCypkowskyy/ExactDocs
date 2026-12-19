"""A version with an active manifest, of a library with AI on."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ActiveVersion:
    """A version with an active manifest, of a library with AI on."""

    library: str
    """The library ID."""
    ref: str
    """The version."""
    manifest_id: str
    """Its active manifest."""
