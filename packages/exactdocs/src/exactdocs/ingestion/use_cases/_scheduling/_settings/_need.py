"""Turn the scheduled checks on while a library has a schedule, off when none has."""

from exactdocs.ingestion.ports.driven import AutoSyncStore, ScheduleSwitch


async def switch_to_need(schedules: AutoSyncStore, switch: ScheduleSwitch) -> None:
    """Turn the tick on while some library has a schedule, off otherwise.

    Args:
        schedules: Where schedules are kept.
        switch: Turns the tick on or off.
    """
    await switch.turn(on=bool(await schedules.list_all()))
