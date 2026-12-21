"""Per-library locks, local to this process."""

import asyncio
import weakref
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class TagLocks:
    """One ``asyncio.Lock`` per library: re-tagging (see ``TagArticleUseCase``), settings edits.

    For re-tagging, create one and give the same object to the importer and to tagging; another
    purpose takes another object. Libraries do not wait on each other; a lock nobody holds or
    waits for is dropped.
    """

    _locks: weakref.WeakValueDictionary[str, asyncio.Lock] = field(
        default_factory=weakref.WeakValueDictionary
    )
    """The locks held or waited for, by lower-case library ID."""

    def of(self, library: str) -> asyncio.Lock:
        """Return the lock of ``library`` (`/owner/repo`, any letter case).

        Args:
            library: The library ID.

        Returns:
            The library's lock, shared by every caller of this object.
        """
        key = library.lower()
        lock = self._locks.get(key)
        if lock is None:
            lock = self._locks[key] = asyncio.Lock()
        return lock
