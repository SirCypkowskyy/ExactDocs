"""Turn a library's scheduled checks off."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import AutoSyncOut, DisableAutoSyncCommand
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    AutoSyncStore,
    LibrarySources,
    ScheduleSwitch,
)
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._scheduling._settings._need import switch_to_need


@dataclass(frozen=True, slots=True, kw_only=True)
class DisableAutoSyncUseCase:
    """Implements ``ports.driving.DisableAutoSync``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    schedules: AutoSyncStore
    """Where schedules are kept."""
    switch: ScheduleSwitch
    """Turns the tick off once no library has a schedule."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: DisableAutoSyncCommand) -> AutoSyncOut:
        """Forget the schedule; every version stays. The last one off stops the tick.

        Args:
            command: The library.

        Returns:
            The schedule, now off.
        """
        await require_role(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        await self.sources.get(library)
        await self.schedules.delete(library)
        await switch_to_need(self.schedules, self.switch)
        return AutoSyncOut.disabled(library)
