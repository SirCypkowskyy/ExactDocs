"""``GetUsageSettingsUseCase``: the operator's decisions."""

from dataclasses import dataclass

from exactdocs.usage.dtos import GetUsageSettingsQuery, UsageSettingsOut
from exactdocs.usage.models import UsagePolicy


@dataclass(frozen=True, slots=True, kw_only=True)
class GetUsageSettingsUseCase:
    """Implements ``ports.driving.GetUsageSettings``."""

    policy: UsagePolicy
    """The operator's decisions."""

    async def __call__(self, query: GetUsageSettingsQuery) -> UsageSettingsOut:
        """Return whether the people leaderboard is on and how long counts are kept.

        Args:
            query: Nothing to choose.

        Returns:
            The settings.
        """
        del query
        return UsageSettingsOut(
            people_leaderboard=self.policy.people_leaderboard,
            retention_months=self.policy.retention.months,
        )
