"""A ledger row's key and totals, and the replay tokens that are over."""

from datetime import date
from typing import Any

from sqlalchemy import Delete, Row, delete, or_

from exactdocs.retrieval.adapters.driven.sqlite._tables import ai_spend_replays
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import SpendEntry, SpendKey, SpendWindow


def spend_key(key: SpendKey) -> dict[str, str]:
    """Write a ledger key as the columns of its row.

    Args:
        key: The key.

    Returns:
        The column values.
    """
    return {
        "scope_kind": key.scope_kind,
        "scope_id": key.scope_id,
        "window_kind": key.window.value,
        "window_start": key.window_start.isoformat(),
    }


def spend_row(row: Row[Any]) -> SpendEntry:
    """Read a ledger row.

    Args:
        row: The row.

    Returns:
        Its totals.
    """
    return SpendEntry(
        scope_kind=SpendScope(row.scope_kind),
        scope_id=row.scope_id,
        window=SpendWindow(row.window_kind),
        window_start=date.fromisoformat(row.window_start),
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        requests=row.requests,
        usd_micros=row.usd_micros,
        unpriced=row.unpriced,
        local_tokens=row.local_tokens,
    )


def old_replays(latest: date) -> Delete:
    """Build the deletion of replay tokens whose window is over (``SpendWindow.kept_since``).

    Args:
        latest: The latest window start of the entries being added (no wall clock: a replay of
            an old response never deletes the token that guards it).

    Returns:
        The statement.
    """
    return delete(ai_spend_replays).where(
        or_(
            *(
                (ai_spend_replays.c.window_kind == window.value)
                & (ai_spend_replays.c.window_start < window.kept_since(latest).isoformat())
                for window in SpendWindow
            )
        )
    )
