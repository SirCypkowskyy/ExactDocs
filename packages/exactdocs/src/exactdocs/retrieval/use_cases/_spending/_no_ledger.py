"""A spend ledger that records nothing, for builds without one."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from exactdocs.retrieval.models import SpendEntry, SpendKey


@dataclass(frozen=True, slots=True, kw_only=True)
class NoSpendLedger:
    """Implements ``ports.driven.SpendLedger`` for a build that records nothing (tests)."""

    async def add(self, entries: Sequence[SpendEntry]) -> None:
        """Record nothing.

        Args:
            entries: The usage.
        """
        del entries

    async def get(self, keys: Sequence[SpendKey]) -> dict[SpendKey, SpendEntry]:
        """Read nothing.

        Args:
            keys: The rows.

        Returns:
            No rows: nothing was spent.
        """
        del keys
        return {}

    async def since(self, first: date) -> list[SpendEntry]:
        """Read nothing.

        Args:
            first: The earliest window start.

        Returns:
            No rows.
        """
        del first
        return []
