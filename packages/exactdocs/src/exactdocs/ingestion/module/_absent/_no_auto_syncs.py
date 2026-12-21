"""No scheduled-check store: no library has a schedule."""

from exactdocs.ingestion.models import AutoSync


class NoAutoSyncs:
    """The default ``auto_syncs`` of ``build``: nothing is kept, so no library is checked."""

    async def get(self, library: str) -> AutoSync | None:
        """Find nothing.

        Args:
            library: The library ID.

        Returns:
            Always ``None``: no library is checked on its own.
        """
        del library
        return None

    async def save(self, auto_sync: AutoSync) -> None:
        """Keep nothing.

        Args:
            auto_sync: The schedule.
        """
        del auto_sync

    async def delete(self, library: str) -> None:
        """Forget nothing: nothing is kept.

        Args:
            library: The library ID.
        """
        del library

    async def list_all(self) -> list[AutoSync]:
        """List no schedule.

        Returns:
            No schedules.
        """
        return []

    async def record_check(self, read: AutoSync, checked: AutoSync) -> bool:
        """Store nothing.

        Args:
            read: The schedule as the check read it.
            checked: The same schedule with the check's result.

        Returns:
            Always False: no schedule is stored.
        """
        del read, checked
        return False
