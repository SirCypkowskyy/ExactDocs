"""The AI spend ledger, as a dictionary of summed rows."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from exactdocs.retrieval.models import SpendEntry, SpendKey, SpendWindow


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemorySpendLedger:
    """Implements ``ports.driven.SpendLedger`` with a dictionary of summed rows."""

    rows: dict[SpendKey, SpendEntry] = field(default_factory=dict)
    """Each row by its key."""
    replays: set[tuple[str, SpendKey]] = field(default_factory=set)
    """The (replay token, row) pairs already added."""

    async def add(self, entries: Sequence[SpendEntry]) -> None:
        """Add each entry to its row, skipping an entry whose token the row has taken.

        Args:
            entries: The usage.
        """
        for entry in entries:
            key = entry.key
            if entry.token is not None:
                if (entry.token, key) in self.replays:
                    continue
                self.replays.add((entry.token, key))
            row = self.rows.get(key)
            self.rows[key] = (SpendEntry.empty(key) if row is None else row).plus(entry)
        if (latest := max((e.window_start for e in entries if e.token), default=None)) is not None:
            # A long-lived process (stdio) keeps only the tokens of windows a replay can reach.
            kept = {window: window.kept_since(latest) for window in SpendWindow}
            stale = {r for r in self.replays if r[1].window_start < kept[r[1].window]}
            self.replays.difference_update(stale)

    async def get(self, keys: Sequence[SpendKey]) -> dict[SpendKey, SpendEntry]:
        """Read the rows that exist.

        Args:
            keys: The rows.

        Returns:
            Each one found.
        """
        return {key: self.rows[key] for key in keys if key in self.rows}

    async def since(self, first: date) -> list[SpendEntry]:
        """Read the rows of windows starting on or after a day.

        Args:
            first: The earliest window start.

        Returns:
            The rows, in key order.
        """
        found = [row for key, row in self.rows.items() if key.window_start >= first]
        return sorted(
            found, key=lambda r: (r.scope_kind, r.scope_id, r.window.value, r.window_start)
        )
