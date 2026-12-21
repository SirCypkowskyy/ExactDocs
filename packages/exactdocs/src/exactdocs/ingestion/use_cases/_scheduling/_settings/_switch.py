"""Turn the scheduled checks on or off as the schedules need."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import AutoSyncStore, ScheduleSwitch
from exactdocs.ingestion.use_cases._scheduling._settings._need import switch_to_need


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchScheduleUseCase:
    """Implements ``ports.driving.SwitchSchedule``."""

    schedules: AutoSyncStore
    """Where schedules are kept."""
    switch: ScheduleSwitch
    """Turns the tick on or off."""

    async def __call__(self) -> None:
        """Tick only while some library has a schedule."""
        await switch_to_need(self.schedules, self.switch)
