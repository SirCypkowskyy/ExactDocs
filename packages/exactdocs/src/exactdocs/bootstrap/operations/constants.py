"""The nightly embedding upkeep: when it queues embedding again, and its lock."""

from typing import Final

WINDOW_RESET_GRACE_SECONDS: Final[float] = 5.0
"""Embedding is queued again this long after each UTC midnight, once the spend windows reset."""
REQUEUE_JITTER_SECONDS: Final[float] = 300.0
"""At most this many seconds more, at random, before the midnight re-queue: processes and
instances sharing a provider do not all wake together."""
REQUEUE_LOCK_KEY: Final[str] = "exactdocs:embedding:requeue"
"""The PostgreSQL advisory lock whose holder runs the midnight re-queue of embedding."""
REQUEUE_TRY_LOCK: Final[str] = "SELECT pg_try_advisory_lock(hashtextextended(:key, 0))"
"""Takes the re-queue's session lock if no other process holds it, without waiting."""
REQUEUE_UNLOCK: Final[str] = "SELECT pg_advisory_unlock(hashtextextended(:key, 0))"
"""Releases one hold of the re-queue's session lock."""
