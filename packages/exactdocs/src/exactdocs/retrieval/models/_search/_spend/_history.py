"""What a spend history shows: one scope's rows of one window kind."""

from dataclasses import dataclass
from datetime import date

from exactdocs.retrieval.constants import (
    SPEND_HISTORY_BEFORE_YEAR_ONE,
    SPEND_INSTANCE_ID,
    SPEND_INSTANCE_WIDE_KINDS,
    SPEND_SCOPE_KINDS,
    SPEND_SCOPE_LIBRARY,
)
from exactdocs.retrieval.errors import InvalidSpendHistoryError, UnknownSpendKeyError
from exactdocs.retrieval.models._search._spend._ledger import SpendKey
from exactdocs.retrieval.models._search._spend._windows import SpendWindow


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendHistorySpan:
    """What a spend history shows: one scope's rows of one window kind, over a range of windows.

    Windows are UTC days or months, both ends included, at most ``SpendWindow.history_limit``.
    """

    scope_kind: str
    """``instance``, ``embedding``, ``library`` or ``user`` (``SPEND_SCOPE_KINDS``)."""
    scope_id: str
    """The library ID (case-folded, as the ledger keeps it) or the account ID; empty for the
    instance-wide kinds."""
    window: SpendWindow
    """Day or month."""
    first: date
    """The first window's first day."""
    last: date
    """The last window's first day."""

    def __post_init__(self) -> None:
        """Refuse a span the ledger cannot show.

        Raises:
            UnknownSpendKeyError: The kind is not one of ``SPEND_SCOPE_KINDS``.
            InvalidSpendHistoryError: The scope ID does not fit the kind, a day is not a
                window's first day, the span ends before it starts or holds too many windows.
        """
        if self.scope_kind not in SPEND_SCOPE_KINDS:
            raise UnknownSpendKeyError(self.scope_kind)
        problem = self._problem()
        if problem is not None:
            raise InvalidSpendHistoryError(problem)

    def _problem(self) -> str | None:
        """Find what keeps the span from being shown.

        Returns:
            What is wrong, or ``None`` when nothing is.
        """
        wide = self.scope_kind in SPEND_INSTANCE_WIDE_KINDS
        if wide and self.scope_id != SPEND_INSTANCE_ID:
            return f"the {self.scope_kind} scope takes no ID"
        if not wide and not self.scope_id:
            return f"the {self.scope_kind} scope needs an ID"
        for day in (self.first, self.last):
            if self.window.containing(day) != day:
                return f"{day.isoformat()} does not start a month"
        windows = self.windows
        if windows < 1:
            return f"it ends ({self.last.isoformat()}) before it starts ({self.first.isoformat()})"
        if windows > (most := self.window.history_limit):
            return f"{windows} {self.window.value}s asked for, at most {most} are shown"
        return None

    @classmethod
    def of(
        cls,
        *,
        scope_kind: str,
        scope_id: str,
        window: SpendWindow,
        first: date | None,
        last: date | None,
        today: date,
    ) -> SpendHistorySpan:
        """Resolve a request for a spend history.

        Any day of a window stands for the window. Without ``last`` the span ends with the
        window holding today; without ``first`` it starts ``window.history_default`` windows
        before its end, that one included.

        Args:
            scope_kind: The scope kind.
            scope_id: The library ID (any letter case) or the account ID; empty for the
                instance-wide kinds.
            window: Day or month.
            first: A day of the first window; ``None`` for the default.
            last: A day of the last window; ``None`` for the one holding today.
            today: Today (UTC).

        Returns:
            The span.

        Raises:
            InvalidSpendHistoryError: The default start would be before the first day there is.
        """
        end = window.containing(last or today)
        if first is not None:
            start = window.containing(first)
        else:
            try:
                start = window.shift(end, 1 - window.history_default)
            except (OverflowError, ValueError) as error:
                raise InvalidSpendHistoryError(SPEND_HISTORY_BEFORE_YEAR_ONE) from error
        if scope_kind == SPEND_SCOPE_LIBRARY:
            scope_id = scope_id.casefold()
        return cls(scope_kind=scope_kind, scope_id=scope_id, window=window, first=start, last=end)

    @property
    def windows(self) -> int:
        """Count the windows the span holds.

        Returns:
            Both ends included; less than 1 for a span that ends before it starts.
        """
        return self.window.windows_between(self.first, self.last)

    def keys(self) -> tuple[SpendKey, ...]:
        """Name the row of every window of the span.

        Returns:
            One key per window, oldest first.
        """
        return tuple(
            SpendKey(
                scope_kind=self.scope_kind,
                scope_id=self.scope_id,
                window=self.window,
                window_start=self.window.shift(self.first, offset),
            )
            for offset in range(self.windows)
        )
