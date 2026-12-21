"""Which jobs a list is about, and how many of them were queued per day."""

from dataclasses import dataclass
from datetime import date, datetime

from exactdocs.ingestion.kinds import VersionOrigin
from exactdocs.ingestion.models._jobs._fields import JobState


@dataclass(frozen=True, slots=True, kw_only=True)
class JobFilter:
    """Which jobs a list is about; every field that is set must match."""

    libraries: frozenset[str] | None = None
    """Only jobs of these libraries, as spelled in the job; ``None``: any library."""
    states: frozenset[JobState] = frozenset()
    """Only jobs in one of these states; empty: any state."""
    kinds: frozenset[str] = frozenset()
    """Only jobs of one of these kinds; empty: any kind."""
    origins: frozenset[VersionOrigin] = frozenset()
    """Only jobs with one of these origins (who queued them); empty: any origin."""
    version: str | None = None
    """Only jobs for this exact ref."""
    text: str | None = None
    """Only jobs whose version, library or error contains this text, any case."""
    created_after: datetime | None = None
    """Only jobs queued at or after this time."""
    created_before: datetime | None = None
    """Only jobs queued before this time."""


@dataclass(frozen=True, slots=True, kw_only=True)
class JobDayCount:
    """How many jobs of one kind, now in one state, were queued on one UTC day."""

    day: date
    """The UTC day the jobs were queued on."""
    state: JobState
    """The state they are in now."""
    kind: str
    """What they do."""
    count: int
    """How many there are; never 0 (a day without such jobs has no count)."""
