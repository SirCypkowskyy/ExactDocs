"""AI spend: per scope and window, the budgets left, and the history per day or month."""

from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import StringConstraints

from exactdocs.retrieval.constants._spending import MICROS_PER_USD
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.models import BudgetLimit, SpendEntry, SpendWindow
from exactdocs_kernel import MAX_NAME


class SpentOut(Dto):
    """What one scope spent in one window, as the providers reported it."""

    input_tokens: int
    """Tokens sent (an LLM step's total, which the harness does not split, is counted here)."""
    output_tokens: int
    """Tokens received."""
    tokens: int
    """Both, less `local_tokens`: what token budgets limit."""
    local_tokens: int
    """Of the input and output tokens, those of in-process (`local`) models: they cost nothing,
    so no token budget counts them."""
    requests: int
    """Calls made."""
    usd: float
    """Their price in US dollars (whole millionths); unpriced calls add nothing."""
    unpriced_requests: int
    """Calls whose model had no known price."""

    @classmethod
    def from_model(cls, spent: SpendEntry) -> Self:
        """Show a ledger row's totals.

        Args:
            spent: The row.

        Returns:
            The DTO.
        """
        return cls(
            input_tokens=spent.input_tokens,
            output_tokens=spent.output_tokens,
            tokens=spent.tokens,
            local_tokens=spent.local_tokens,
            requests=spent.requests,
            usd=spent.usd_micros / MICROS_PER_USD,
            unpriced_requests=spent.unpriced,
        )


class BudgetOut(Dto):
    """One limit on a scope, and what is left of it in the current window."""

    window: SpendWindow
    """`day` or `month` (UTC)."""
    window_start: date
    """The current window's first day."""
    resets_at: datetime
    """When the next window starts."""
    usd_limit: float | None
    """The ceiling in US dollars; null when dollars are not limited."""
    usd_left: float | None
    """Dollars left (never below 0); null when dollars are not limited."""
    tokens_limit: int | None
    """The ceiling in tokens; null when tokens are not limited."""
    tokens_left: int | None
    """Tokens left (never below 0); null when tokens are not limited."""
    reached: bool
    """The limit is used up: the scope's calls are skipped until `resets_at`."""
    own_usd_limit: float | None = None
    """A library's own dollar ceiling when it is higher than `usd_limit`, the instance's
    per-library limit that applies instead; null otherwise."""
    own_tokens_limit: int | None = None
    """A library's own token ceiling when it is higher than `tokens_limit`, the instance's
    per-library limit that applies instead; null otherwise."""

    @classmethod
    def from_model(
        cls, limit: BudgetLimit, spent: SpendEntry, at: datetime, own: BudgetLimit | None = None
    ) -> Self:
        """Show a limit against what its row spent.

        Args:
            limit: The limit that applies (for a library, the tighter of its own and the
                instance's).
            spent: The row of the current window.
            at: Now.
            own: A library's own limit for the same window, if it has one.

        Returns:
            The DTO.
        """
        usd_limit = limit.usd_micros
        own_usd = None if own is None else own.usd_micros
        own_tokens = None if own is None else own.tokens
        return cls(
            window=limit.window,
            window_start=limit.window.start(at),
            resets_at=limit.window.resets_at(at),
            usd_limit=None if usd_limit is None else usd_limit / MICROS_PER_USD,
            usd_left=(
                None if usd_limit is None else max(0, usd_limit - spent.usd_micros) / MICROS_PER_USD
            ),
            tokens_limit=limit.tokens,
            tokens_left=None if limit.tokens is None else max(0, limit.tokens - spent.tokens),
            reached=limit.reached(spent),
            own_usd_limit=(
                own_usd / MICROS_PER_USD
                if own_usd is not None and usd_limit is not None and own_usd > usd_limit
                else None
            ),
            own_tokens_limit=(
                own_tokens
                if own_tokens is not None and limit.tokens is not None and own_tokens > limit.tokens
                else None
            ),
        )


class ScopeUsageOut(Dto):
    """What one scope spent today and this month, and its budgets."""

    scope: str
    """`instance`, `embedding` (embedding runs, instance-wide), `library` or `user`."""
    id: str
    """The library ID or the account ID; empty for `instance` and `embedding`."""
    day: SpentOut
    """Spent today (UTC)."""
    month: SpentOut
    """Spent this month (UTC)."""
    budgets: list[BudgetOut]
    """The limits on this scope; empty when none is set."""


class AiUsageOut(Dto):
    """Spend and budget left per scope: the instance, embedding runs, each library and user."""

    at: datetime
    """When the totals were read."""
    llm_searches_per_minute: int | None
    """LLM searches each caller may make per minute; null when not limited."""
    scopes: list[ScopeUsageOut]
    """The instance and the embedding budget first, then each library and user that spent
    something this month."""


SpendScope = Literal["instance", "embedding", "library", "user"]
"""A spend ledger scope kind (``SPEND_SCOPE_KINDS``), as the usage and its history name it."""


class SpendHistoryQuery(Dto):
    """Which scope's spend to show per UTC day or month, over which range."""

    scope: SpendScope = "instance"
    """`instance`, `embedding` (embedding runs, instance-wide), `library` or `user`."""
    id: Annotated[str, StringConstraints(max_length=MAX_NAME)] = ""
    """The library ID (any letter case) or the account ID; empty for `instance` and
    `embedding`."""
    window: SpendWindow = SpendWindow.DAY
    """`day` or `month`."""
    first: date | None = None
    """A day of the first window (any day of a month stands for the month); default: 30 days or
    12 months before `last`, that one included."""
    last: date | None = None
    """A day of the last window; default: today (UTC)."""


class SpendHistoryEntryOut(SpentOut):
    """What the scope spent in one window; zero for a window it spent nothing in."""

    window_start: date
    """The window's first day (UTC)."""

    @classmethod
    def from_model(cls, spent: SpendEntry) -> Self:
        """Show a ledger row's totals with the window they are of.

        Args:
            spent: The row.

        Returns:
            The DTO.
        """
        return cls(
            window_start=spent.window_start,
            **SpentOut.from_model(spent).model_dump(),
        )


class SpendHistoryOut(Dto):
    """What one scope spent per UTC day or month: one entry per window, oldest first."""

    scope: SpendScope
    """The scope kind."""
    id: str
    """The library ID (case-folded) or the account ID; empty for `instance` and `embedding`."""
    window: SpendWindow
    """`day` or `month`."""
    first: date
    """The first window's first day."""
    last: date
    """The last window's first day."""
    entries: list[SpendHistoryEntryOut]
    """Every window from `first` to `last`, both included, each once."""
