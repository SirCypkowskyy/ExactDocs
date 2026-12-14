"""``Clock`` port and ``SystemClock``, so code that reads the time can run on a fixed one."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    """Driven port for the current time, so time-dependent logic stays testable."""

    def now(self) -> datetime:
        """Return the current time.

        Returns:
            The current, timezone-aware time.
        """
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemClock:
    """Real wall clock (UTC)."""

    def now(self) -> datetime:
        """Return the current UTC time.

        Returns:
            The current time, in UTC.
        """
        return datetime.now(UTC)
