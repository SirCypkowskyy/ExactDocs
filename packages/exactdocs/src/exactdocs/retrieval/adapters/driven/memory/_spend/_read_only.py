"""The AI spend ledger over a database this process may not write."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from exactdocs.retrieval.adapters.driven.memory._spend._ledger import InMemorySpendLedger
from exactdocs.retrieval.adapters.driven.memory._spend._totals import summed_rows
from exactdocs.retrieval.models import SpendEntry, SpendKey
from exactdocs.retrieval.ports.driven import SpendLedger

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadOnlySpendLedger:
    """Implements ``ports.driven.SpendLedger`` over a database this process may not write.

    A stdio MCP process opens the database read-only: it reads the shared rows, so the
    instance's and the libraries' budgets hold. It adds what it spends to those rows through
    ``writer``, the one narrow writable connection it has (#274), with the same keys and replay
    tokens as a server; when there is no writer, or a write fails, it keeps that spend in memory
    instead, added to what it reads, for as long as it runs.
    """

    shared: SpendLedger
    """The instance's ``retrieval_ai_spend`` rows, read only."""
    writer: SpendLedger | None = None
    """The same rows over the ledger's own writable connection; ``None``: none is open."""
    local: InMemorySpendLedger = field(default_factory=InMemorySpendLedger)
    """What this process spent and could not write to the shared rows."""

    async def add(self, entries: Sequence[SpendEntry]) -> None:
        """Add the usage to the shared rows, or keep it in this process if that fails.

        A failed write never fails the AI call that spent: it is logged and counted here. An
        entry whose replay token this process already kept is skipped before the write: the
        failed transaction may have left the token unclaimed in the shared rows (or, on a lost
        ``COMMIT``, claimed it), so writing it now could count it twice in what this process reads.

        Args:
            entries: The usage.
        """
        kept = self.local.replays
        entries = [e for e in entries if e.token is None or (e.token, e.key) not in kept]
        if not entries:
            return
        if self.writer is not None:
            try:
                await self.writer.add(entries)
            except Exception:
                _logger.warning(
                    "Could not add this process's AI spend to the shared ledger; it is counted "
                    "in this process only until it exits.",
                    exc_info=True,
                )
            else:
                return
        await self.local.add(entries)

    async def get(self, keys: Sequence[SpendKey]) -> dict[SpendKey, SpendEntry]:
        """Read the shared rows plus this process's spend.

        Args:
            keys: The rows.

        Returns:
            Each row either side has.
        """
        return summed_rows(await self.shared.get(keys), await self.local.get(keys))

    async def since(self, first: date) -> list[SpendEntry]:
        """Read the rows of windows starting on or after a day, both sides summed.

        Args:
            first: The earliest window start.

        Returns:
            The rows, in key order.
        """
        shared = {row.key: row for row in await self.shared.since(first)}
        local = {row.key: row for row in await self.local.since(first)}
        summed = summed_rows(shared, local)
        return sorted(
            summed.values(),
            key=lambda r: (r.scope_kind, r.scope_id, r.window.value, r.window_start),
        )
