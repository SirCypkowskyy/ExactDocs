"""``GetAccountUsageUseCase``: one account's own usage."""

from dataclasses import dataclass

from exactdocs.usage.dtos import AccountUsageQuery, UsageGroupOut, UsageStats
from exactdocs.usage.models import Dimension, Grouping, Span
from exactdocs.usage.use_cases._reports._groups import group_of, listed_groups, total_of
from exactdocs.usage.use_cases._reports._operations import grouped
from exactdocs.usage.use_cases._reports._stored import UsageReports


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAccountUsageUseCase:
    """Implements ``ports.driving.GetAccountUsage``."""

    reports: UsageReports
    """The stored counts, written up to date."""

    async def __call__(self, query: AccountUsageQuery) -> UsageStats:
        """Report one account's own usage per period, broken down as asked.

        Args:
            query: The account, the periods and the breakdown.

        Returns:
            Its counts per period and per group.
        """
        await self.reports.fresh()
        account = query.account_id
        spans = self.reports.spans(query)
        whole = Span(first=spans[0].first, last=spans[-1].last)
        series = await self.reports.series(query.period, spans, account=account)
        by = Grouping(query.by)
        groups: list[UsageGroupOut] = []
        if by is Grouping.LIBRARY:
            found = await self.reports.sums(
                whole, (Dimension.LIBRARY, Dimension.OPERATION), account=account
            )
            groups = [
                group_of(counts, library=name or None)
                for name, counts in grouped(found, lambda s: s.library or "").items()
            ]
        elif by is Grouping.CREDENTIAL:
            found = await self.reports.sums(
                whole, (Dimension.CREDENTIAL, Dimension.OPERATION), account=account
            )
            groups = [
                group_of(counts, token_id=token or None)
                for token, counts in grouped(found, lambda s: s.token or "").items()
            ]
        listed, groups_total = listed_groups(groups, None, query.limit)
        return UsageStats(
            period=query.period,
            since=whole.first,
            until=whole.last,
            by=by,
            total=total_of(series),
            series=series,
            groups=listed,
            groups_total=groups_total,
        )
