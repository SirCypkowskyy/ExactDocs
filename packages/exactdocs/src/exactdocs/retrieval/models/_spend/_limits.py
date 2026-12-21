"""Spend ceilings: one per kind of scope and window, the ones reached, and a library's own."""

from dataclasses import dataclass
from datetime import datetime

from exactdocs.retrieval.constants._spending import (
    BUDGET_NOT_POSITIVE,
    BUDGET_WITHOUT_CEILING,
)
from exactdocs.retrieval.errors import InvalidBudgetError, UnknownSpendKeyError
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models._spend._ledger import SpendEntry, SpendKey
from exactdocs.retrieval.models._spend._windows import SpendWindow


@dataclass(frozen=True, slots=True, kw_only=True)
class BudgetLimit:
    """A ceiling on one kind of scope in one window: each scope of the kind has its own."""

    scope_kind: SpendScope
    """The scopes it limits: ``instance``, every ``library``, every ``user``, or ``embedding``."""
    window: SpendWindow
    """Per UTC day or month."""
    usd_micros: int | None = None
    """The most millionths of a US dollar; ``None``: US dollars are not limited."""
    tokens: int | None = None
    """The most tokens (input and output); ``None``: tokens are not limited."""

    def __post_init__(self) -> None:
        """Refuse a limit that limits nothing, or nothing at all.

        Raises:
            InvalidBudgetError: No ceiling, or a ceiling below one.
            UnknownSpendKeyError: The scope kind is not one of ``SpendScope``.
        """
        if self.scope_kind not in SpendScope:
            raise UnknownSpendKeyError(self.scope_kind)
        if self.usd_micros is None and self.tokens is None:
            raise InvalidBudgetError(BUDGET_WITHOUT_CEILING)
        if (self.usd_micros is not None and self.usd_micros < 1) or (
            self.tokens is not None and self.tokens < 1
        ):
            raise InvalidBudgetError(BUDGET_NOT_POSITIVE)

    def key(self, scope_id: str, at: datetime) -> SpendKey:
        """Find the row this limit reads for one scope at a time.

        Args:
            scope_id: The scope.
            at: An aware time.

        Returns:
            The row of the window holding ``at``.
        """
        return SpendKey(
            scope_kind=self.scope_kind,
            scope_id=scope_id,
            window=self.window,
            window_start=self.window.start(at),
        )

    def reached(self, spent: SpendEntry) -> bool:
        """Say whether a row has used this limit up.

        Args:
            spent: The row's totals.

        Returns:
            True at or past either ceiling.
        """
        return (self.usd_micros is not None and spent.usd_micros >= self.usd_micros) or (
            self.tokens is not None and spent.tokens >= self.tokens
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ReachedBudget:
    """A limit a scope has used up, and when its window resets."""

    limit: BudgetLimit
    """The limit."""
    scope_id: str
    """The scope that used it up."""
    resets_at: datetime
    """The end of its window."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BudgetCeiling:
    """The most one library may spend in a window, as the instance's limits set it."""

    usd_micros: int | None = None
    """Millionths of a US dollar; ``None``: not limited."""
    tokens: int | None = None
    """Tokens; ``None``: not limited."""
