"""The instance's spend limits and LLM search rate limit, and how a library's own apply."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from exactdocs.retrieval.constants import (
    MICROS_PER_USD,
    RATE_LIMIT_BELOW_ONE,
    SPEND_SCOPE_INSTANCE,
    SPEND_SCOPE_LIBRARY,
)
from exactdocs.retrieval.errors import InvalidBudgetError, LibraryBudgetAboveInstanceError
from exactdocs.retrieval.models._search._spend._ledger import SpendEntry, SpendKey
from exactdocs.retrieval.models._search._spend._limits import (
    BudgetCeiling,
    BudgetLimit,
    ReachedBudget,
)
from exactdocs.retrieval.models._search._spend._windows import SpendWindow


def _raised_over(value: int | None, ceiling: int | None, stored: int | None) -> bool:
    """Say whether a library's own ceiling goes over the instance's and was not stored so.

    Args:
        value: The ceiling as it would be saved; ``None``: not limited by the library.
        ceiling: The instance's; ``None``: no ceiling.
        stored: The library's ceiling as stored now; ``None``: none.

    Returns:
        True when it is over the instance's and higher than the stored one (or new).
    """
    if value is None or ceiling is None or value <= ceiling:
        return False
    return stored is None or value > stored


def _tighter(first: int | None, second: int | None) -> int | None:
    """Pick the lower of two ceilings, where ``None`` is no ceiling.

    Args:
        first: One ceiling.
        second: The other.

    Returns:
        The lower one; ``None`` only when neither is set.
    """
    if first is None:
        return second
    if second is None:
        return first
    return min(first, second)


@dataclass(frozen=True, slots=True, kw_only=True)
class Budgets:
    """The instance's spend limits and LLM search rate limit (docs/decisions/ai-retrieval/cost.md).

    Limits are checked before each call or batch, so a burst can overshoot by the calls already
    in flight. With no limits nothing is refused; spend is still recorded.
    """

    limits: tuple[BudgetLimit, ...] = ()
    """Every ceiling."""
    llm_searches_per_minute: int | None = None
    """LLM searches each caller may make per minute; ``None``: not limited."""

    def __post_init__(self) -> None:
        """Refuse a rate limit below one.

        Raises:
            InvalidBudgetError: ``llm_searches_per_minute`` is below one.
        """
        if self.llm_searches_per_minute is not None and self.llm_searches_per_minute < 1:
            raise InvalidBudgetError(RATE_LIMIT_BELOW_ONE)

    @property
    def limits_usd(self) -> bool:
        """Say whether any limit is in US dollars (then every model must have a price).

        Returns:
            True when one is.
        """
        return any(limit.usd_micros is not None for limit in self.limits)

    def ceiling(self, window: SpendWindow) -> BudgetCeiling:
        """Say how much one library may spend in a window at most, as the instance sets it.

        Args:
            window: Day or month.

        Returns:
            The lowest instance and per-library ceilings of the window; ``None`` parts are
            not limited.
        """
        usd = [
            limit.usd_micros
            for limit in self.limits
            if limit.window is window
            and limit.scope_kind in {SPEND_SCOPE_INSTANCE, SPEND_SCOPE_LIBRARY}
            and limit.usd_micros is not None
        ]
        tokens = [
            limit.tokens
            for limit in self.limits
            if limit.window is window
            and limit.scope_kind in {SPEND_SCOPE_INSTANCE, SPEND_SCOPE_LIBRARY}
            and limit.tokens is not None
        ]
        return BudgetCeiling(
            usd_micros=min(usd) if usd else None, tokens=min(tokens) if tokens else None
        )

    def check_library(self, own: Sequence[BudgetLimit], stored: Sequence[BudgetLimit] = ()) -> None:
        """Refuse a library's own budgets that go over what the instance allows a library.

        A ceiling the library already had is kept even when the instance's limit was lowered
        below it since: only raising one over the instance's is refused (the tighter applies).

        Args:
            own: The library's budgets as they would be saved.
            stored: Its budgets as they are stored now.

        Raises:
            LibraryBudgetAboveInstanceError: One is raised over the instance's ceiling.
        """
        before = {limit.window: limit for limit in stored}
        for limit in own:
            ceiling = self.ceiling(limit.window)
            kept = before.get(limit.window)
            period = "daily" if limit.window is SpendWindow.DAY else "monthly"
            if _raised_over(
                limit.usd_micros, ceiling.usd_micros, kept.usd_micros if kept else None
            ):
                what, most = f"{period}_usd", f"{(ceiling.usd_micros or 0) / MICROS_PER_USD:g} USD"
                raise LibraryBudgetAboveInstanceError(what, most)
            if _raised_over(limit.tokens, ceiling.tokens, kept.tokens if kept else None):
                what, most = f"{period}_tokens", f"{ceiling.tokens} tokens"
                raise LibraryBudgetAboveInstanceError(what, most)

    def for_library(self, own: Sequence[BudgetLimit]) -> Budgets:
        """Apply a library's own budgets: per window, the tighter of its own and the instance's.

        Args:
            own: The library's budgets (scope kind ``library``).

        Returns:
            The limits a call of that library is checked against; these limits when it has none.
        """
        if not own:
            return self
        merged: list[BudgetLimit] = [
            limit for limit in self.limits if limit.scope_kind != SPEND_SCOPE_LIBRARY
        ]
        for window in SpendWindow:
            mine = next((limit for limit in own if limit.window is window), None)
            theirs = next(
                (
                    limit
                    for limit in self.limits
                    if limit.scope_kind == SPEND_SCOPE_LIBRARY and limit.window is window
                ),
                None,
            )
            if mine is None or theirs is None:
                if (kept := mine or theirs) is not None:
                    merged.append(kept)
                continue
            merged.append(
                BudgetLimit(
                    scope_kind=SPEND_SCOPE_LIBRARY,
                    window=window,
                    usd_micros=_tighter(mine.usd_micros, theirs.usd_micros),
                    tokens=_tighter(mine.tokens, theirs.tokens),
                )
            )
        return replace(self, limits=tuple(merged))

    def keys(self, scopes: Sequence[tuple[str, str]], at: datetime) -> tuple[SpendKey, ...]:
        """List the rows the limits on these scopes read.

        Args:
            scopes: (kind, ID) of each scope a call counts to.
            at: When the call would be made.

        Returns:
            One key per limit and scope of its kind, without repeats.
        """
        keys = {
            limit.key(scope_id, at): None
            for limit in self.limits
            for kind, scope_id in scopes
            if kind == limit.scope_kind
        }
        return tuple(keys)

    def reached(
        self,
        scopes: Sequence[tuple[str, str]],
        rows: Mapping[SpendKey, SpendEntry],
        at: datetime,
    ) -> ReachedBudget | None:
        """Find a limit one of these scopes has used up.

        Args:
            scopes: (kind, ID) of each scope a call counts to.
            rows: The rows ``keys`` named, as read; a missing row has spent nothing.
            at: When the call would be made.

        Returns:
            The used-up limit whose window resets last, or ``None`` when every one has room.
        """
        found: ReachedBudget | None = None
        for limit in self.limits:
            for kind, scope_id in scopes:
                if kind != limit.scope_kind:
                    continue
                key = limit.key(scope_id, at)
                if not limit.reached(rows.get(key) or SpendEntry.empty(key)):
                    continue
                resets_at = limit.window.resets_at(at)
                if found is None or resets_at > found.resets_at:
                    found = ReachedBudget(limit=limit, scope_id=scope_id, resets_at=resets_at)
        return found
