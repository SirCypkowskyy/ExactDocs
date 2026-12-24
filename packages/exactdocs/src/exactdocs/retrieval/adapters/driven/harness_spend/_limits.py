"""The budgets, the price and the per-call limits of one LLM step."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelResponse
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness.spend_limits import Budget, SpendLimits

from exactdocs.retrieval.adapters.driven.harness_spend._store import LedgerSpendStore
from exactdocs.retrieval.constants._spending import (
    LLM_REQUEST_LIMIT,
    LLM_TOKEN_LIMIT,
    MICROS_PER_USD,
    TOKENS_PER_MILLION,
)
from exactdocs.retrieval.kinds import SPEND_INSTANCE_WIDE_KINDS, SpendScope
from exactdocs.retrieval.models import (
    AiCaller,
    BudgetLimit,
    Budgets,
    ModelPrice,
    SpendWindow,
)
from exactdocs.retrieval.ports.driven import SpendLedger


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentLimits:
    """What every LLM step runs with: the shared budgets and pydantic-ai's per-call limits."""

    spend: SpendLimits[object]
    """The harness capability: refuses a request once a window is used up, and records spend."""
    usage: UsageLimits
    """At most ``LLM_REQUEST_LIMIT`` requests and ``LLM_TOKEN_LIMIT`` tokens per step."""


def _scoped(scope_id: str) -> Callable[[RunContext[object]], str]:
    """Return a harness scope that always names one scope.

    Args:
        scope_id: The library or account ID.

    Returns:
        The scope function.
    """

    def scope(ctx: RunContext[object]) -> str:
        """Name the scope, whatever the run.

        Args:
            ctx: The run.

        Returns:
            The scope ID.
        """
        del ctx
        return scope_id

    return scope


def _budget(
    kind: SpendScope, scope_id: str, window: SpendWindow, limit: BudgetLimit | None
) -> Budget[object]:
    """Build the harness budget of one scope and window: a ceiling, or a plain counter.

    Args:
        kind: The scope kind, the budget's name (so ``ledger_key`` finds the row).
        scope_id: The scope.
        window: Day or month.
        limit: Its ceiling, if any.

    Returns:
        The budget.
    """
    usd = None
    tokens = None
    if limit is not None:
        usd = None if limit.usd_micros is None else Decimal(limit.usd_micros) / MICROS_PER_USD
        tokens = limit.tokens
    return Budget(
        name=kind,
        window=window.value,
        usd=usd,
        tokens=tokens,
        scope=None if kind in SPEND_INSTANCE_WIDE_KINDS else _scoped(scope_id),
    )


def agent_limits(
    *,
    ledger: SpendLedger,
    budgets: Budgets,
    caller: AiCaller,
    clock: Callable[[], datetime],
    price: ModelPrice | None,
) -> AgentLimits:
    """Build the limits of one LLM step for a caller.

    Every scope the caller counts to (instance, library, user) gets a day and a month budget,
    with the ceiling the instance sets for its kind or none (a counter), so the step's spend
    lands in the same rows budgets read.

    Args:
        ledger: The ``retrieval_ai_spend`` rows.
        budgets: The limits of the caller's library: pass ``AiSpend.limits_for(caller.scopes())``
            (or ``Budgets.for_library(own)``), never the instance's ``Budgets`` alone, or the
            agent does not see a library's own budget (#102). TODO(#94): the first agent
            pipeline wires this in.
        caller: The library and the account the step runs for.
        clock: The current time; read in UTC, so the harness's day and month buckets are the
            ledger's UTC windows whatever zone the clock answers in.
        price: The step's model price as retrieval's price book has it (the operator's
            ``[ai.prices]``, zero for ``local``); ``None`` leaves pricing to the bundled
            genai-prices data, as the harness does by default.

    Returns:
        The capability for the agent and the usage limits for its run.
    """
    ceilings = {(limit.scope_kind, limit.window): limit for limit in budgets.limits}
    harness_budgets = [
        _budget(kind, scope_id, window, ceilings.get((kind, window)))
        for kind, scope_id in caller.scopes()
        for window in SpendWindow
    ]
    return AgentLimits(
        spend=SpendLimits(
            budgets=harness_budgets,
            store=LedgerSpendStore(ledger=ledger),
            clock=_in_utc(clock),
            price=None if price is None else _priced(price),
        ),
        usage=UsageLimits(request_limit=LLM_REQUEST_LIMIT, total_tokens_limit=LLM_TOKEN_LIMIT),
    )


def _in_utc(clock: Callable[[], datetime]) -> Callable[[], datetime]:
    """Read a clock in UTC.

    Args:
        clock: Any aware clock.

    Returns:
        The same instant, in UTC.
    """

    def now() -> datetime:
        """Read the clock.

        Returns:
            Its time, in UTC.
        """
        return clock().astimezone(UTC)

    return now


def _priced(price: ModelPrice) -> Callable[[ModelResponse], Decimal]:
    """Price a response at a known model price (the harness's ``price`` function).

    Args:
        price: US dollars per million input and output tokens.

    Returns:
        The function: the response's reported tokens at that price, exact in decimals.
    """
    per_input = Decimal(str(price.input_usd_per_million)) / TOKENS_PER_MILLION
    per_output = Decimal(str(price.output_usd_per_million)) / TOKENS_PER_MILLION

    def priced(response: ModelResponse) -> Decimal:
        """Price one response.

        Args:
            response: The model's response, with the usage the provider reported.

        Returns:
            Its cost in US dollars.
        """
        usage = response.usage
        return usage.input_tokens * per_input + usage.output_tokens * per_output

    return priced
