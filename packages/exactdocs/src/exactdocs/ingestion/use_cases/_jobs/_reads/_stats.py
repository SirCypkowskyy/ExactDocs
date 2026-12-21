"""Count the jobs by state."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from exactdocs.ingestion.constants import DEFAULT_STATS_DAYS, MAX_STATS_DAYS
from exactdocs.ingestion.dtos import JobStats, JobStatsQuery
from exactdocs.ingestion.errors import InvalidStatsRangeError
from exactdocs.ingestion.ports.driven import JobRepository
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class GetJobStatsUseCase:
    """Implements ``ports.driving.GetJobStats``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells today's date, the default last day."""

    async def __call__(self, query: JobStatsQuery) -> JobStats:
        """Count the jobs queued on each UTC day from ``start`` to ``end``, both included.

        One grouped query; the days without jobs are filled in with zeros here.

        Args:
            query: The days; without ``end`` the range ends today, without ``start`` it covers
                ``DEFAULT_STATS_DAYS`` days.

        Returns:
            One entry per day, oldest first.

        Raises:
            InvalidStatsRangeError: The range ends before it starts, or is longer than
                ``MAX_STATS_DAYS`` days.
        """
        end = query.end or self.clock.now().astimezone(UTC).date()
        start = query.start or end - timedelta(days=DEFAULT_STATS_DAYS - 1)
        if start > end:
            message = f"`from` ({start}) is after `to` ({end})"
            raise InvalidStatsRangeError(message)
        if (end - start).days + 1 > MAX_STATS_DAYS:
            message = f"at most {MAX_STATS_DAYS} days at once, from `from` to `to`"
            raise InvalidStatsRangeError(message)
        counts = await self.jobs.daily_counts(
            start=datetime.combine(start, datetime.min.time(), tzinfo=UTC),
            end=datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=UTC),
        )
        return JobStats.of(counts, start=start, end=end)
