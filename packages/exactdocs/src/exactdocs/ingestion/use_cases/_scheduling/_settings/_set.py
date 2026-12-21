"""Schedule a library's checks."""

import uuid
from dataclasses import dataclass

from exactdocs.ingestion.dtos import AutoSyncOut, SetAutoSyncCommand
from exactdocs.ingestion.models import Access, AutoSync
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    AutoSyncStore,
    LibrarySources,
    ScheduleSwitch,
)
from exactdocs.ingestion.use_cases._access import require_role


@dataclass(frozen=True, slots=True, kw_only=True)
class SetAutoSyncUseCase:
    """Implements ``ports.driving.SetAutoSync``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    schedules: AutoSyncStore
    """Where schedules are kept."""
    switch: ScheduleSwitch
    """Turns the tick on."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: SetAutoSyncCommand) -> AutoSyncOut:
        """Store the schedule; the library is due at once, so the next tick checks it.

        Args:
            command: The library and its schedule.

        Returns:
            The schedule as stored.
        """
        await require_role(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        await self.sources.get(library)
        auto_sync = AutoSync(
            library=library,
            tag_pattern=command.tag_pattern,
            keep_last=command.keep_last,
            interval_minutes=command.interval_minutes,
            sync_branches=command.sync_branches,
            revision=uuid.uuid4().hex,
        )
        await self.schedules.save(auto_sync)
        await self.switch.turn(on=True)
        return AutoSyncOut.from_model(auto_sync)
