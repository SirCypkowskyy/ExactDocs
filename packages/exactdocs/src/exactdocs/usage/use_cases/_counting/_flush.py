"""``FlushUsageUseCase``: writing the pending counts."""

import logging
from dataclasses import dataclass

from exactdocs.usage.dtos import (
    FlushedUsage,
    FlushUsageCommand,
)
from exactdocs.usage.models import (
    UsageTally,
)
from exactdocs.usage.ports.driven import UsageCounts

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class FlushUsageUseCase:
    """Implements ``ports.driving.FlushUsage``."""

    tally: UsageTally
    """The counts waiting to be written."""
    counts: UsageCounts
    """The stored daily counts."""

    async def __call__(self, command: FlushUsageCommand) -> FlushedUsage:
        """Add the pending counts to the stored ones, in one transaction.

        A write that fails (or is cancelled) puts the counts back, so the next write carries
        them; the failure is raised.

        Args:
            command: Nothing to choose.

        Returns:
            How many counters were written and how many counts were dropped meanwhile.
        """
        del command
        pending, dropped = self.tally.take()
        if dropped:
            logger.warning(
                "%d usage counts were dropped: too many counters waited to be written", dropped
            )
        if pending:
            try:
                await self.counts.add(pending)
            except BaseException:
                self.tally.put_back(pending)
                raise
        return FlushedUsage(written=len(pending), dropped=dropped)
