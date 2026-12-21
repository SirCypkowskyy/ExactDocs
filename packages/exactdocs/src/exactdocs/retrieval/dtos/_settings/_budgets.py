"""A library's own spend limits per UTC day and month."""

from collections.abc import Sequence
from typing import Self

from pydantic import Field

from exactdocs.retrieval.constants._spending import MICROS_PER_USD
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.dtos._settings._dollars import dollars
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import BudgetCeiling, BudgetLimit, SpendWindow


class LibraryBudgets(Dto):
    """A library's own spend limits per UTC day and month; null: not limited by the library."""

    daily_usd: float | None = Field(default=None, gt=0)
    """US dollars per day."""
    monthly_usd: float | None = Field(default=None, gt=0)
    """US dollars per month."""
    daily_tokens: int | None = Field(default=None, ge=1)
    """Tokens per day."""
    monthly_tokens: int | None = Field(default=None, ge=1)
    """Tokens per month."""

    def limits(self) -> tuple[BudgetLimit, ...]:
        """Turn the settings into the library's own limits.

        Returns:
            One limit per window that has a ceiling.
        """
        found: list[BudgetLimit] = []
        for window, usd, tokens in (
            (SpendWindow.DAY, self.daily_usd, self.daily_tokens),
            (SpendWindow.MONTH, self.monthly_usd, self.monthly_tokens),
        ):
            if usd is None and tokens is None:
                continue
            found.append(
                BudgetLimit(
                    scope_kind=SpendScope.LIBRARY,
                    window=window,
                    usd_micros=None if usd is None else max(1, round(usd * MICROS_PER_USD)),
                    tokens=tokens,
                )
            )
        return tuple(found)

    @classmethod
    def from_limits(cls, limits: Sequence[BudgetLimit]) -> Self:
        """Show a library's own limits.

        Args:
            limits: The limits, at most one per window.

        Returns:
            The DTO.
        """
        by = {limit.window: limit for limit in limits}
        day, month = by.get(SpendWindow.DAY), by.get(SpendWindow.MONTH)
        return cls(
            daily_usd=dollars(day.usd_micros if day else None),
            monthly_usd=dollars(month.usd_micros if month else None),
            daily_tokens=day.tokens if day else None,
            monthly_tokens=month.tokens if month else None,
        )

    @classmethod
    def from_ceilings(cls, day: BudgetCeiling, month: BudgetCeiling) -> Self:
        """Show the most a library's own limits may be.

        Args:
            day: The instance's ceiling per day.
            month: Its ceiling per month.

        Returns:
            The DTO.
        """
        return cls(
            daily_usd=dollars(day.usd_micros),
            monthly_usd=dollars(month.usd_micros),
            daily_tokens=day.tokens,
            monthly_tokens=month.tokens,
        )
