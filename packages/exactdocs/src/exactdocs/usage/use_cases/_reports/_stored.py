"""``UsageReports``: the stored counts every report reads."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from exactdocs.usage.constants import DEFAULT_PERIODS
from exactdocs.usage.dtos import (
    FlushUsageCommand,
    UsageBucketOut,
    UsageRange,
)
from exactdocs.usage.models import (
    Dimension,
    Operation,
    Period,
    Span,
    UsageSelection,
    UsageSum,
    period_of,
    periods_until,
)
from exactdocs.usage.ports.driven import UsageCounts
from exactdocs.usage.ports.driving import FlushUsage
from exactdocs.usage.use_cases._days import utc_today
from exactdocs.usage.use_cases._reports._groups import bucket_of
from exactdocs.usage.use_cases._reports._operations import empty_counts
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageReports:
    """What every report shares: the stored counts, written up to date, over a range of days."""

    counts: UsageCounts
    """The stored daily counts."""
    flush: FlushUsage
    """Writes the pending counts first, so a report includes the requests just served."""
    clock: Clock
    """The current time."""

    def today(self) -> date:
        """Return today in UTC.

        Returns:
            Today's UTC date.
        """
        return utc_today(self.clock)

    async def fresh(self) -> None:
        """Write the pending counts; a failure is logged and the report reads what is stored."""
        try:
            await self.flush(FlushUsageCommand())
        except Exception:
            logger.warning(
                "could not write the pending usage counts before a report", exc_info=True
            )

    def spans(self, query: UsageRange) -> list[Span]:
        """Return the periods a report covers, oldest first.

        Args:
            query: The kind and number of periods, and a day of the last one.

        Returns:
            The periods.
        """
        count = query.periods or DEFAULT_PERIODS[query.period.value]
        return periods_until(query.period, query.until or self.today(), count)

    async def sums(
        self,
        span: Span,
        by: Iterable[Dimension],
        *,
        account: str | None = None,
        library: str | None = None,
        operation: Operation | None = None,
    ) -> list[UsageSum]:
        """Sum the stored counts of a span.

        Args:
            span: The days.
            by: The columns to sum by.
            account: Only this account's counts.
            library: Only this library's counts.
            operation: Only this operation's counts.

        Returns:
            The sums.
        """
        selection = UsageSelection(
            first=span.first,
            last=span.last,
            by=frozenset(by),
            account=account,
            library=library,
            operation=operation,
        )
        return list(await self.counts.sums(selection))

    async def series(
        self,
        period: Period,
        spans: list[Span],
        *,
        account: str | None = None,
        library: str | None = None,
    ) -> list[UsageBucketOut]:
        """Return one bucket per period, zeros included.

        Args:
            period: The kind of period.
            spans: The periods, oldest first.
            account: Only this account's counts.
            library: Only this library's counts.

        Returns:
            The buckets, oldest first.
        """
        whole = Span(first=spans[0].first, last=spans[-1].last)
        buckets = {span.first: empty_counts() for span in spans}
        dimensions = (Dimension.DAY, Dimension.OPERATION)
        for found in await self.sums(whole, dimensions, account=account, library=library):
            if found.day is None or found.operation is None:
                continue
            bucket = buckets.get(period_of(period, found.day).first)
            if bucket is not None:
                bucket[found.operation] += found.count
        return [bucket_of(span, buckets[span.first]) for span in spans]
