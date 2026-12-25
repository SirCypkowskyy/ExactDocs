"""The ledger as the harness's ``BatchSpendStore``."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic_ai_harness.spend_limits import SpendEntry as HarnessEntry
from pydantic_ai_harness.spend_limits import Spent

from exactdocs.retrieval.constants._spending import (
    HARNESS_ANY_SCOPE,
    HARNESS_KEY_PARTS,
    HARNESS_KEY_SEPARATOR,
    HARNESS_MONTH_BUCKET,
    MICROS_PER_USD,
    SPEND_INSTANCE_ID,
)
from exactdocs.retrieval.errors import UnknownSpendKeyError
from exactdocs.retrieval.kinds import SPEND_INSTANCE_WIDE_KINDS, SpendScope
from exactdocs.retrieval.models import (
    SpendEntry,
    SpendKey,
    SpendWindow,
)
from exactdocs.retrieval.ports.driven import SpendLedger


def ledger_key(key: str) -> SpendKey:
    """Parse a harness ``SpendEntry.key`` into the ledger's row key.

    The harness key is ``<budget name>|<window>|<scope>|<bucket>``. Our budgets are named after
    the scope kind; an instance-wide kind is unscoped (``*``); a day's bucket is ``YYYY-MM-DD``
    and a month's ``YYYY-MM``.

    Args:
        key: The harness key.

    Returns:
        The row it counts to.

    Raises:
        UnknownSpendKeyError: Not a key of a budget ``agent_limits`` made (another window, a
            scope that does not fit its kind, a bucket in another format).
    """
    parts = key.split(HARNESS_KEY_SEPARATOR)
    if len(parts) != HARNESS_KEY_PARTS:
        raise UnknownSpendKeyError(key)
    kind, window_name, scope, bucket = parts
    if (kind in SPEND_INSTANCE_WIDE_KINDS) != (scope == HARNESS_ANY_SCOPE):
        raise UnknownSpendKeyError(key)
    if window_name not in SpendWindow or kind not in SpendScope:
        raise UnknownSpendKeyError(key)
    window, kind = SpendWindow(window_name), SpendScope(kind)
    if window is SpendWindow.MONTH and not re.fullmatch(HARNESS_MONTH_BUCKET, bucket):
        raise UnknownSpendKeyError(key)
    first_day = f"{bucket}-01" if window is SpendWindow.MONTH else bucket
    try:
        start = date.fromisoformat(first_day)
    except ValueError:
        raise UnknownSpendKeyError(key) from None
    if start.isoformat() != first_day:  # fromisoformat also reads 20261107 and other forms
        raise UnknownSpendKeyError(key)
    scope_id = SPEND_INSTANCE_ID if scope == HARNESS_ANY_SCOPE else scope
    return SpendKey(scope_kind=kind, scope_id=scope_id, window=window, window_start=start)


def _spent(row: SpendEntry | None) -> Spent:
    """Show a ledger row as the harness reads a window.

    Args:
        row: The row; ``None`` when nothing was spent.

    Returns:
        Its totals, US dollars exact to the millionth.
    """
    if row is None:
        return Spent()
    return Spent(
        usd=Decimal(row.usd_micros) / MICROS_PER_USD,
        tokens=row.tokens,
        requests=row.requests,
        unpriced_requests=row.unpriced,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class LedgerSpendStore:
    """Implements the harness ``BatchSpendStore`` (structurally) over ``ports.driven.SpendLedger``.

    Not the deprecated ``SpendStore``: every window of a response is added in one transaction,
    and the response's replay token keeps a replayed accrual from counting twice.
    """

    ledger: SpendLedger
    """The ``retrieval_ai_spend`` rows."""

    async def get_many(self, keys: Sequence[str]) -> Mapping[str, Spent]:
        """Read what each window has accumulated.

        Args:
            keys: Harness keys.

        Returns:
            Each key's totals; a window never written reads as zero.
        """
        parsed = {key: ledger_key(key) for key in keys}
        rows = await self.ledger.get(list(dict.fromkeys(parsed.values())))
        return {key: _spent(rows.get(row_key)) for key, row_key in parsed.items()}

    async def add_many(self, entries: Sequence[HarnessEntry]) -> Mapping[str, Spent]:
        """Add every window's share of one response, then read the new totals.

        The harness reports one token total per response: it is booked as input tokens.

        Args:
            entries: The shares, one per window.

        Returns:
            Each key's total after the addition.
        """
        added = []
        for entry in entries:
            key = ledger_key(entry.key)
            added.append(
                SpendEntry(
                    scope_kind=key.scope_kind,
                    scope_id=key.scope_id,
                    window=key.window,
                    window_start=key.window_start,
                    input_tokens=entry.tokens,
                    requests=entry.requests,
                    usd_micros=round(entry.usd * MICROS_PER_USD),
                    unpriced=entry.unpriced,
                    token=entry.token,
                )
            )
        await self.ledger.add(added)
        return await self.get_many([entry.key for entry in entries])
