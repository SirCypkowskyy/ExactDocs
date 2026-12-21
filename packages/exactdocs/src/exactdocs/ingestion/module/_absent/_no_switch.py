"""No schedule switch: no tick to turn on or off."""


class NoSwitch:
    """The default ``schedule_switch`` of ``build``: no tick to turn on or off."""

    async def turn(self, *, on: bool) -> None:
        """Do nothing: there is no tick.

        Args:
            on: Whether the tick should run.
        """
        del on
