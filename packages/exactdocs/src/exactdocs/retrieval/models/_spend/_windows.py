"""The budget windows of the spend ledger, in UTC."""

from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

from exactdocs.retrieval.constants._spending import (
    MONTHS_PER_YEAR,
    REPLAY_RETAIN_DAYS,
    SPEND_HISTORY_DEFAULT_DAYS,
    SPEND_HISTORY_DEFAULT_MONTHS,
    SPEND_HISTORY_MAX_DAYS,
    SPEND_HISTORY_MAX_MONTHS,
)


class SpendWindow(StrEnum):
    """A budget window of the spend ledger, in UTC."""

    DAY = "day"
    MONTH = "month"

    def start(self, at: datetime) -> date:
        """Find the first day of the window that holds ``at``.

        Args:
            at: An aware time.

        Returns:
            The window's first day, in UTC.
        """
        return self.containing(at.astimezone(UTC).date())

    def containing(self, day: date) -> date:
        """Find the first day of the window that holds a day.

        Args:
            day: A UTC day.

        Returns:
            The day itself for ``day``, the first of its month for ``month``.
        """
        return day if self is SpendWindow.DAY else day.replace(day=1)

    def shift(self, start: date, windows: int) -> date:
        """Find the window some windows after (or, when negative, before) another.

        Args:
            start: A window's first day.
            windows: How many windows to move.

        Returns:
            That window's first day.
        """
        if self is SpendWindow.DAY:
            return start + timedelta(days=windows)
        months = start.year * MONTHS_PER_YEAR + start.month - 1 + windows
        return date(months // MONTHS_PER_YEAR, months % MONTHS_PER_YEAR + 1, 1)

    def windows_between(self, first: date, last: date) -> int:
        """Count the windows from one to another, both included.

        Args:
            first: The first window's first day.
            last: The last window's first day.

        Returns:
            How many windows; 0 or less when ``last`` is before ``first``.
        """
        if self is SpendWindow.DAY:
            return (last - first).days + 1
        return (last.year - first.year) * MONTHS_PER_YEAR + last.month - first.month + 1

    @property
    def history_limit(self) -> int:
        """The most windows one spend history shows.

        Returns:
            ``SPEND_HISTORY_MAX_DAYS`` or ``SPEND_HISTORY_MAX_MONTHS``.
        """
        return SPEND_HISTORY_MAX_DAYS if self is SpendWindow.DAY else SPEND_HISTORY_MAX_MONTHS

    @property
    def history_default(self) -> int:
        """The windows a spend history shows when it is not told where to start.

        Returns:
            ``SPEND_HISTORY_DEFAULT_DAYS`` or ``SPEND_HISTORY_DEFAULT_MONTHS``.
        """
        if self is SpendWindow.DAY:
            return SPEND_HISTORY_DEFAULT_DAYS
        return SPEND_HISTORY_DEFAULT_MONTHS

    def kept_since(self, latest: date) -> date:
        """Find the oldest window start whose replay tokens are still kept.

        A response is replayed within the hour: a day's tokens are kept ``REPLAY_RETAIN_DAYS``
        days, a month's until the month after it ends.

        Args:
            latest: The newest window start being written.

        Returns:
            Tokens of windows starting before it can be dropped.
        """
        if self is SpendWindow.DAY:
            return latest - timedelta(days=REPLAY_RETAIN_DAYS)
        return (latest.replace(day=1) - timedelta(days=1)).replace(day=1)

    def resets_at(self, at: datetime) -> datetime:
        """Find when the window that holds ``at`` ends: the next UTC midnight or first of month.

        Args:
            at: An aware time.

        Returns:
            The first moment of the next window, in UTC.
        """
        first = self.start(at)
        if self is SpendWindow.DAY:
            following = first + timedelta(days=1)
        elif first.month == MONTHS_PER_YEAR:
            following = first.replace(year=first.year + 1, month=1)
        else:
            following = first.replace(month=first.month + 1)
        return datetime(following.year, following.month, following.day, tzinfo=UTC)
