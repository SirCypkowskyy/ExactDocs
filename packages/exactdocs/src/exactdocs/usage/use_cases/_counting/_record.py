"""``RecordUsageUseCase``: counting a request in memory."""

from dataclasses import dataclass

from exactdocs.usage.constants import NO_ACCOUNT, NO_TOKEN
from exactdocs.usage.dtos import RecordUsageCommand
from exactdocs.usage.models import UsageKey, UsageTally, counted_library
from exactdocs.usage.use_cases._days import utc_today
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordUsageUseCase:
    """Implements ``ports.driving.RecordUsage``."""

    tally: UsageTally
    """The counts waiting to be written."""
    clock: Clock
    """The current time: which UTC day a request counts to."""

    async def __call__(self, command: RecordUsageCommand) -> None:
        """Count the request to today, its account, token and library.

        Args:
            command: What the request did, about which libraries, and who made it.
        """
        self.tally.add(
            UsageKey(
                day=utc_today(self.clock),
                account=command.account_id or NO_ACCOUNT,
                token=command.token_id or NO_TOKEN,
                library=counted_library(command.libraries),
                operation=command.operation,
            )
        )
