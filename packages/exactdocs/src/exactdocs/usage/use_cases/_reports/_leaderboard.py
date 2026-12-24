"""``GetLeaderboardUseCase``: libraries or people ranked."""

from dataclasses import dataclass

from exactdocs.usage.dtos import Leaderboard, LeaderboardEntryOut, ViewLeaderboardQuery
from exactdocs.usage.errors import PeopleLeaderboardOffError
from exactdocs.usage.models import (
    Dimension,
    Operation,
    Span,
    Subject,
    UsagePolicy,
    period_of,
    previous_of,
    ranks,
)
from exactdocs.usage.ports.driven import LibraryAccess, People
from exactdocs.usage.use_cases._reports._shown import shown_people
from exactdocs.usage.use_cases._reports._stored import UsageReports


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLeaderboardUseCase:
    """Implements ``ports.driving.GetLeaderboard``."""

    reports: UsageReports
    """The stored counts, written up to date."""
    people: People
    """Who may be shown by name."""
    libraries: LibraryAccess
    """Which libraries the viewer may read."""
    policy: UsagePolicy
    """Whether the people leaderboard is on."""

    async def __call__(self, query: ViewLeaderboardQuery) -> Leaderboard:
        """Rank libraries or people by a metric over a period, and give the previous rank.

        Both periods are ranked among the same visible subjects: libraries the viewer may read,
        or people who opted in. A subject with nothing counted is not ranked.

        Args:
            query: The subject, metric, period and the account viewing.

        Returns:
            The ranked entries.

        Raises:
            PeopleLeaderboardOffError: People were asked for while the board is off.
        """
        people = query.subject is Subject.PEOPLE
        if people and not self.policy.people_leaderboard:
            raise PeopleLeaderboardOffError
        await self.reports.fresh()
        span = period_of(query.period, query.at or self.reports.today())
        before = previous_of(query.period, span)
        dimension = Dimension.ACCOUNT if people else Dimension.LIBRARY
        operation = query.metric.operation
        current = await self._values(span, dimension, operation)
        previous = await self._values(before, dimension, operation)
        asked = set(current) | set(previous)
        if people:
            names = await shown_people(self.people, self.policy, asked)
        else:
            names = {library: library for library in await self.libraries.readable(asked)}
        now = ranks({key: value for key, value in current.items() if key in names})
        then = ranks({key: value for key, value in previous.items() if key in names})
        entries = [
            LeaderboardEntryOut(
                rank=now[key],
                previous_rank=then.get(key),
                value=current[key],
                library=None if people else key,
                account_id=key if people else None,
                username=names[key] if people else None,
                you=people and key == query.viewer_id,
            )
            for key in sorted(now, key=lambda key: (now[key], names[key], key))
        ]
        listed = entries[: query.limit]
        mine = [entry for entry in entries[query.limit :] if entry.you]
        return Leaderboard(
            subject=query.subject,
            metric=query.metric,
            period=query.period,
            start=span.first,
            end=span.last,
            previous_start=before.first,
            previous_end=before.last,
            total=sum(current[key] for key in now),
            ranked=len(entries),
            entries=listed,
            you=mine[0] if mine else None,
        )

    async def _values(
        self, span: Span, dimension: Dimension, operation: Operation
    ) -> dict[str, int]:
        """Return each library's or account's count of one operation over a span.

        Args:
            span: The days.
            dimension: ``library`` or ``account``.
            operation: The operation counted.

        Returns:
            The counts, without the requests counted to no library or no account.
        """
        values: dict[str, int] = {}
        for found in await self.reports.sums(span, (dimension,), operation=operation):
            key = found.library if dimension is Dimension.LIBRARY else found.account
            if key:
                values[key] = values.get(key, 0) + found.count
        return values
