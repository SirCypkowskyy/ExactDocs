"""What AI calls cost and the limits they count against."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.retrieval.models import Budgets, ModelPrice
from exactdocs.retrieval.ports.driven import CallRates, Prices, SpendLedger


@dataclass(frozen=True, slots=True, kw_only=True)
class Spending:
    """The ledger, prices and limits of AI spend. Without any, nothing is recorded or limited."""

    spend: SpendLedger | None = None
    """Records the AI usage."""
    prices: Prices | None = None
    """Prices the usage (the bundled price list)."""
    price_overrides: Mapping[str, ModelPrice] | None = None
    """The operator's prices by ``<profile>:<model>``."""
    budgets: Budgets | None = None
    """The spend limits and the LLM search rate limit."""
    call_rates: CallRates | None = None
    """Counts LLM searches per caller; they are not rate limited without it."""
