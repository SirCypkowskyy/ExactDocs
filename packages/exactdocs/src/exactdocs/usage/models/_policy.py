"""What the operator decided: the people leaderboard and how long counts are kept."""

from dataclasses import dataclass, field
from datetime import date

from exactdocs.usage.constants import DEFAULT_RETENTION_MONTHS, MAX_RETENTION_MONTHS
from exactdocs.usage.errors import InvalidRetentionError
from exactdocs.usage.models._periods import months_before


@dataclass(frozen=True, slots=True, kw_only=True)
class Retention:
    """How long daily counts are kept: a whole number of months, counted back from today."""

    months: int = DEFAULT_RETENTION_MONTHS
    """The months kept, today's included."""

    def __post_init__(self) -> None:
        """Check the number of months.

        Raises:
            InvalidRetentionError: It is not between 1 and ``MAX_RETENTION_MONTHS``.
        """
        if not 1 <= self.months <= MAX_RETENTION_MONTHS:
            message = f"usage counts are kept for 1 to {MAX_RETENTION_MONTHS} months"
            raise InvalidRetentionError(message)

    def first_kept(self, today: date) -> date:
        """Return the first day whose counts are kept; every earlier day's are deleted.

        Args:
            today: Today, in UTC.

        Returns:
            The day ``months`` months before today (13 months: 2025-10-23 on 2026-11-23).
        """
        return months_before(today, self.months)


@dataclass(frozen=True, slots=True, kw_only=True)
class UsagePolicy:
    """What the operator decided about usage counts (configuration, not stored)."""

    people_leaderboard: bool = False
    """Whether the people leaderboard is on. Off: nobody is shown by name to anyone else, not
    even to operators, whatever they opted into."""
    retention: Retention = field(default_factory=Retention)
    """How long daily counts are kept."""
