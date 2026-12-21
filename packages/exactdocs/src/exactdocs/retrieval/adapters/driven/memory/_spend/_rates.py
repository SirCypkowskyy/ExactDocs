"""LLM search rates per caller, over a sliding minute in this process."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from exactdocs.retrieval.constants._spending import RATE_WINDOW_SECONDS


@dataclass(
    slots=True, kw_only=True
)  # conventions: allow-mutable-dataclass -- per-process call times
class InMemoryCallRates:
    """Implements ``ports.driven.CallRates`` with a sliding minute per caller, in this process.

    The limit is per process: several server processes on one PostgreSQL database each allow
    the limit (the budgets, in the shared ledger, hold across processes).
    """

    calls: dict[str, list[datetime]] = field(default_factory=dict)
    """Each caller's calls in the last minute, oldest first."""

    async def allow(self, key: str, limit: int, now: datetime) -> bool:
        """Count a call unless the caller made ``limit`` calls in the last minute.

        Args:
            key: Whose calls.
            limit: The most calls per minute.
            now: The time of the call.

        Returns:
            True when it is allowed (and counted).
        """
        start = now - timedelta(seconds=RATE_WINDOW_SECONDS)
        recent = [at for at in self.calls.get(key, ()) if at > start]
        allowed = len(recent) < limit
        if allowed:
            recent.append(now)
        if recent:
            self.calls[key] = recent
        else:
            self.calls.pop(key, None)
        return allowed
