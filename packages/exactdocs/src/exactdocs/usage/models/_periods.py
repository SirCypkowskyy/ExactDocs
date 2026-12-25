"""Calendar periods in UTC, and the runs of days they cover."""

import calendar
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum


class Period(StrEnum):
    """A calendar period in UTC: what counts are added up over."""

    DAY = "day"
    """One UTC day."""
    WEEK = "week"
    """An ISO week, Monday to Sunday."""
    MONTH = "month"
    """A calendar month."""
    YEAR = "year"
    """A calendar year."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Span:
    """A run of whole UTC days, both ends included: one period, or several."""

    first: date
    """The first day."""
    last: date
    """The last day (included)."""

    def __contains__(self, day: object) -> bool:
        """Tell whether a day falls in the span.

        Args:
            day: The day.

        Returns:
            Whether it is between ``first`` and ``last``, both included.
        """
        return isinstance(day, date) and self.first <= day <= self.last


def period_of(period: Period, day: date) -> Span:
    """Return the period of the given kind that holds a day.

    Args:
        period: Day, ISO week, month or year.
        day: The day.

    Returns:
        The period's first and last day.
    """
    match period:
        case Period.DAY:
            return Span(first=day, last=day)
        case Period.WEEK:
            monday = day - timedelta(days=day.weekday())
            return Span(first=monday, last=monday + timedelta(days=6))
        case Period.MONTH:
            last = calendar.monthrange(day.year, day.month)[1]
            return Span(first=day.replace(day=1), last=day.replace(day=last))
        case Period.YEAR:
            return Span(first=date(day.year, 1, 1), last=date(day.year, 12, 31))


def previous_of(period: Period, span: Span) -> Span:
    """Return the period of the same kind just before one.

    Args:
        period: The kind of period.
        span: A period of that kind.

    Returns:
        The period before it.
    """
    return period_of(period, span.first - timedelta(days=1))


def periods_until(period: Period, until: date, count: int) -> list[Span]:
    """Return ``count`` consecutive periods, oldest first, the last one holding ``until``.

    Args:
        period: The kind of period.
        until: A day of the last period.
        count: How many periods (at least one).

    Returns:
        The periods.
    """
    spans = [period_of(period, until)]
    while len(spans) < count:
        spans.append(previous_of(period, spans[-1]))
    return spans[::-1]


def months_before(day: date, months: int) -> date:
    """Return the same day of the month ``months`` months earlier (the month's last if shorter).

    Args:
        day: The day.
        months: How many months back.

    Returns:
        The earlier day.
    """
    index = day.year * 12 + day.month - 1 - months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day.day, last))


def days(span: Span) -> Iterator[date]:
    """Yield every day of a span, in order.

    Args:
        span: The span.

    Yields:
        Its days.
    """
    day = span.first
    while day <= span.last:
        yield day
        day += timedelta(days=1)
