"""``InMemoryAutoSyncStore``: schedules in a dict."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.ingestion.models import AutoSync


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryAutoSyncStore:
    """Implements ``ports.driven.AutoSyncStore``. For tests."""

    schedules: dict[str, AutoSync] = field(default_factory=dict)
    """The stored schedules, by library ID."""

    async def get(self, library: str) -> AutoSync | None:
        """Return the library's schedule, or ``None``.

        Args:
            library: The library ID.

        Returns:
            The schedule, or ``None``.
        """
        return self.schedules.get(library)

    async def save(self, auto_sync: AutoSync) -> None:
        """Store the schedule.

        Args:
            auto_sync: The schedule.
        """
        self.schedules[auto_sync.library] = auto_sync

    async def delete(self, library: str) -> None:
        """Forget the library's schedule.

        Args:
            library: The library ID.
        """
        self.schedules.pop(library, None)

    async def record_check(self, read: AutoSync, checked: AutoSync) -> bool:
        """Store the check if the schedule is still the one it read.

        Args:
            read: The schedule as the check read it.
            checked: The same schedule with the check's result.

        Returns:
            True when it was stored.
        """
        stored = self.schedules.get(read.library)
        if stored is None or (stored.revision, stored.checked_at) != (
            read.revision,
            read.checked_at,
        ):
            return False
        self.schedules[read.library] = checked
        return True

    async def list_all(self) -> Sequence[AutoSync]:
        """Return every schedule, by library.

        Returns:
            The schedules.
        """
        return [self.schedules[k] for k in sorted(self.schedules)]
