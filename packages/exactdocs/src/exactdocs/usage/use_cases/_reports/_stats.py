"""``GetUsageStatsUseCase``: the instance's usage."""

from dataclasses import dataclass

from exactdocs.usage.dtos import UsageGroupOut, UsageStats, UsageStatsQuery
from exactdocs.usage.models import Dimension, Grouping, Span, UsagePolicy
from exactdocs.usage.ports.driven import People
from exactdocs.usage.use_cases._reports._groups import group_of, listed_groups, total_of
from exactdocs.usage.use_cases._reports._operations import grouped
from exactdocs.usage.use_cases._reports._shown import shown_people
from exactdocs.usage.use_cases._reports._stored import UsageReports


@dataclass(frozen=True, slots=True, kw_only=True)
class GetUsageStatsUseCase:
    """Implements ``ports.driving.GetUsageStats``."""

    reports: UsageReports
    """The stored counts, written up to date."""
    people: People
    """Who may be shown by name."""
    policy: UsagePolicy
    """Whether the people leaderboard is on: without it, nobody is shown by name."""

    async def __call__(self, query: UsageStatsQuery) -> UsageStats:
        """Report the instance's usage per period, broken down as asked.

        Args:
            query: The periods, the breakdown and an optional library.

        Returns:
            The counts per period and per group.
        """
        await self.reports.fresh()
        library = None if query.library is None else query.library.casefold()
        spans = self.reports.spans(query)
        whole = Span(first=spans[0].first, last=spans[-1].last)
        series = await self.reports.series(query.period, spans, library=library)
        groups: list[UsageGroupOut] = []
        others = None
        match query.by:
            case Grouping.LIBRARY:
                found = await self.reports.sums(
                    whole, (Dimension.LIBRARY, Dimension.OPERATION), library=library
                )
                groups = [
                    group_of(counts, library=name or None)
                    for name, counts in grouped(found, lambda s: s.library or "").items()
                ]
            case Grouping.ACCOUNT | Grouping.CREDENTIAL:
                groups, others = await self._people(query.by, whole, library)
            case Grouping.NONE:
                pass
        listed, groups_total = listed_groups(groups, others, query.limit)
        return UsageStats(
            period=query.period,
            since=whole.first,
            until=whole.last,
            by=query.by,
            total=total_of(series),
            series=series,
            groups=listed,
            groups_total=groups_total,
        )

    async def _people(
        self, by: Grouping, whole: Span, library: str | None
    ) -> tuple[list[UsageGroupOut], UsageGroupOut | None]:
        """Break the counts down by person (and token): named people, then everyone else.

        Args:
            by: ``account`` or ``token``.
            whole: The days.
            library: Only this library's counts.

        Returns:
            One group per named person (or person and token), and the group of the rest.
        """
        tokens = by is Grouping.CREDENTIAL
        dimensions = [Dimension.ACCOUNT, Dimension.OPERATION]
        if tokens:
            dimensions.append(Dimension.CREDENTIAL)
        found = await self.reports.sums(whole, dimensions, library=library)
        names = await shown_people(
            self.people, self.policy, {s.account for s in found if s.account}
        )
        named = grouped(
            (s for s in found if s.account in names), lambda s: (s.account or "", s.token or "")
        )
        rest = grouped((s for s in found if s.account not in names), lambda _: "")
        groups = [
            group_of(
                counts,
                account_id=account,
                username=names[account],
                token_id=(token or None) if tokens else None,
            )
            for (account, token), counts in named.items()
        ]
        others = group_of(rest[""], others=True) if rest else None
        return groups, others
