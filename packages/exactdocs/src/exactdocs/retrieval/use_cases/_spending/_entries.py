"""Price model calls and turn them into spend ledger entries."""

from collections.abc import Sequence
from datetime import datetime

from exactdocs.retrieval.constants._spending import TOKENS_PER_MILLION
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import AiCaller, ModelPrice, SpendEntry, SpendWindow


def estimated_usd(tokens: int, usd_per_million: float | None) -> float | None:
    """Price some input tokens.

    Args:
        tokens: The tokens.
        usd_per_million: The input price per million tokens; ``None`` when unknown.

    Returns:
        US dollars, or ``None`` without a price.
    """
    return None if usd_per_million is None else tokens * usd_per_million / TOKENS_PER_MILLION


def spend_entries(
    at: datetime,
    scopes: Sequence[tuple[SpendScope, str]],
    *,
    input_tokens: int,
    output_tokens: int = 0,
    requests: int,
    price: ModelPrice | None,
    local: bool = False,
) -> tuple[SpendEntry, ...]:
    """Write one call's usage as ledger entries: one per scope and UTC window.

    Args:
        at: When the calls were made.
        scopes: (kind, ID) of each scope they count to.
        input_tokens: Tokens the provider reported sending.
        output_tokens: Tokens it reported receiving.
        requests: Calls made.
        price: The model's price, if known.
        local: The model runs in this process (a ``local`` profile): its tokens are recorded as
            ``local_tokens``, which no token budget counts.

    Returns:
        One entry per scope and window (day, month).
    """
    micros = 0 if price is None else price.usd_micros(input_tokens, output_tokens)
    free = input_tokens + output_tokens if local else 0
    return tuple(
        SpendEntry(
            scope_kind=kind,
            scope_id=scope_id,
            window=window,
            window_start=window.start(at),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            requests=requests,
            usd_micros=micros,
            unpriced=requests if price is None else 0,
            local_tokens=free,
        )
        for kind, scope_id in scopes
        for window in SpendWindow
    )


def embedding_spend(
    at: datetime,
    *,
    library: str,
    input_tokens: int,
    requests: int,
    usd_per_million: float | None,
    local: bool = False,
) -> tuple[SpendEntry, ...]:
    """Write one embedding batch's usage as ledger entries.

    The same rows LLM spend uses (docs/decisions/ai-retrieval/cost.md, *Cost and budgets*), the
    instance's and the library's, plus the instance-wide ``embedding`` rows the separate
    embedding budget reads.

    Args:
        at: When the calls were made.
        library: The library whose chunks were embedded.
        input_tokens: Tokens the provider reported.
        requests: Calls made.
        usd_per_million: The model's input price per million tokens, if known.
        local: The model runs in this process: its tokens count toward no token budget.

    Returns:
        One entry per scope (embedding, instance, library) and window (day, month).
    """
    price = None if usd_per_million is None else ModelPrice(input_usd_per_million=usd_per_million)
    return spend_entries(
        at,
        AiCaller(library=library).embedding_scopes(),
        input_tokens=input_tokens,
        requests=requests,
        price=price,
        local=local,
    )
