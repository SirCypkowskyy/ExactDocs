"""The row the release check is kept in, as it is read."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class State:
    """The stored row."""

    enabled: bool | None = None
    """The web UI's switch."""
    latest: str | None = None
    """The latest stable release found."""
    checked_at: datetime | None = None
    """The last request."""
