"""Model prices from a fixed table (tests)."""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class StaticPrices:
    """Implements ``ports.driven.Prices`` from a fixed table (tests)."""

    input_prices: Mapping[tuple[str, str], float] = field(default_factory=dict)
    """US dollars per million input tokens, by (profile kind, model)."""
    output_prices: Mapping[tuple[str, str], float] = field(default_factory=dict)
    """US dollars per million output tokens, by (profile kind, model)."""

    def input_usd_per_million(self, profile_kind: str, model: str) -> float | None:
        """Look the model up.

        Args:
            profile_kind: The profile's kind.
            model: The model.

        Returns:
            Its price, or ``None``.
        """
        return self.input_prices.get((profile_kind, model))

    def output_usd_per_million(self, profile_kind: str, model: str) -> float | None:
        """Look the model's output price up.

        Args:
            profile_kind: The profile's kind.
            model: The model.

        Returns:
            Its price, or ``None``.
        """
        return self.output_prices.get((profile_kind, model))
