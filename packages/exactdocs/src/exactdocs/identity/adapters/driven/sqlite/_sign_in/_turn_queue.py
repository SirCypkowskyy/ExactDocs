"""Where one process's sign-in attempts wait, before they take a connection."""

import asyncio
import weakref
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnQueue:
    """Where one process's sign-in attempts wait for their turn before taking a connection."""

    connections: asyncio.Semaphore
    """Turns that may hold a connection at once."""
    keys: weakref.WeakValueDictionary[str, asyncio.Lock] = field(
        default_factory=weakref.WeakValueDictionary
    )
    """One lock per key, dropped once no attempt holds or awaits it."""

    def lock(self, key: str) -> asyncio.Lock:
        """Return the key's lock, making it if no attempt holds it.

        Args:
            key: The throttle key.

        Returns:
            The lock.
        """
        lock = self.keys.get(key)
        if lock is None:
            lock = self.keys[key] = asyncio.Lock()
        return lock
