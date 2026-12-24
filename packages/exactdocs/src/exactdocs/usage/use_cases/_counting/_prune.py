"""``PruneUsageUseCase``: deleting the counts past the retention."""

from dataclasses import dataclass

from exactdocs.usage.dtos import PrunedUsage, PruneUsageCommand
from exactdocs.usage.models import UsagePolicy
from exactdocs.usage.ports.driven import UsageCounts
from exactdocs.usage.use_cases._days import utc_today
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class PruneUsageUseCase:
    """Implements ``ports.driving.PruneUsage``."""

    counts: UsageCounts
    """The stored daily counts."""
    policy: UsagePolicy
    """The retention."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: PruneUsageCommand) -> PrunedUsage:
        """Delete the counts of every day before the retention's first kept day.

        Args:
            command: Nothing to choose.

        Returns:
            The first day kept and how many counters were deleted.
        """
        del command
        first_kept = self.policy.retention.first_kept(utc_today(self.clock))
        return PrunedUsage(first_kept=first_kept, deleted=await self.counts.prune(first_kept))
