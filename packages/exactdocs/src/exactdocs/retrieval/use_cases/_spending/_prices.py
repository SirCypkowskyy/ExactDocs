"""Model prices: the operator's own, then the bundled list; in-process models are free."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.models import ModelPrice, ModelRef
from exactdocs.retrieval.ports.driven import Prices


@dataclass(frozen=True, slots=True, kw_only=True)
class PriceBook:
    """Prices models: the operator's price for a ``<profile>:<model>``, else the bundled list.

    In-process models (``local``) cost nothing; their tokens are still recorded, but count toward
    no token budget (``SpendEntry.local_tokens``). Never fetched over the network.
    """

    listed: Prices | None = None
    """The bundled price list; without it only overrides and free kinds are priced."""
    overrides: Mapping[str, ModelPrice] = field(default_factory=dict)
    """The operator's prices (``[ai.prices."<profile>:<model>"]``)."""

    def price(self, ref: ModelRef, profile_kind: str) -> ModelPrice | None:
        """Find a model's price.

        Args:
            ref: The model, ``<profile>:<model>``.
            profile_kind: Its profile's kind.

        Returns:
            The price, or ``None`` when nobody knows it.
        """
        if (override := self.overrides.get(str(ref))) is not None:
            return override
        if profile_kind in FREE_PROFILE_KINDS:
            return ModelPrice(input_usd_per_million=0.0)
        if self.listed is None:
            return None
        listed_input = self.listed.input_usd_per_million(profile_kind, ref.model)
        if listed_input is None:
            return None
        listed_output = self.listed.output_usd_per_million(profile_kind, ref.model)
        return ModelPrice(
            input_usd_per_million=listed_input, output_usd_per_million=listed_output or 0.0
        )
