"""The spend ledger's rows: their key and the usage added to them."""

from dataclasses import dataclass, replace
from datetime import date

from exactdocs.retrieval.constants._spending import SPEND_SCOPE_KINDS
from exactdocs.retrieval.errors import UnknownSpendKeyError
from exactdocs.retrieval.models._spend._windows import SpendWindow


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendKey:
    """The ledger's own row key: (scope kind, scope ID, window, window start).

    Our format, not the harness's: its ``SpendEntry.key`` is parsed into this one by the
    ``BatchSpendStore`` adapter, so a harness that changed its keys could not split the spend
    over two sets of rows.
    """

    scope_kind: str
    """``instance``, ``library``, ``user`` or ``embedding``."""
    scope_id: str
    """The library ID, the account ID, or empty for the instance-wide kinds."""
    window: SpendWindow
    """Day or month."""
    window_start: date
    """The window's first day (UTC)."""

    def __post_init__(self) -> None:
        """Refuse a scope kind the ledger does not have.

        Raises:
            UnknownSpendKeyError: The kind is not one of ``SPEND_SCOPE_KINDS``.
        """
        if self.scope_kind not in SPEND_SCOPE_KINDS:
            raise UnknownSpendKeyError(self.scope_kind)


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendEntry:
    """Usage to add to one row of the spend ledger: one scope in one window.

    A row is keyed by (scope kind, scope ID, window, window start); the ledger adds an entry to
    its row atomically. Budgets read the same rows. Read back, an entry is a row's totals.
    """

    scope_kind: str
    """``instance``, ``library``, ``user`` or ``embedding`` (``SPEND_SCOPE_KINDS``)."""
    scope_id: str
    """Who spent: a library ID, an account ID, or empty for the instance-wide kinds."""
    window: SpendWindow
    """Day or month."""
    window_start: date
    """The window's first day (UTC)."""
    input_tokens: int = 0
    """Tokens sent, as the provider reported them. The harness reports one total per response,
    which is booked here."""
    output_tokens: int = 0
    """Tokens received (none for embeddings)."""
    requests: int = 0
    """Calls made."""
    usd_micros: int = 0
    """Their price in millionths of a US dollar; 0 when the price is unknown."""
    unpriced: int = 0
    """Of ``requests``, those whose price is unknown (so ``usd_micros`` leaves them out)."""
    local_tokens: int = 0
    """Of the input and output tokens, those of in-process (``local``) models: recorded, so the
    usage shows them, but never counted toward a token budget (``tokens``), since they cost
    nothing (#284)."""
    token: str | None = None
    """Identifies the response the entry comes from: an entry whose token its row has already
    taken is not added again (a replayed accrual). ``None``: always added."""

    @classmethod
    def empty(cls, key: SpendKey) -> SpendEntry:
        """Start a row with nothing spent.

        Args:
            key: The row.

        Returns:
            Its totals, all zero.
        """
        return cls(
            scope_kind=key.scope_kind,
            scope_id=key.scope_id,
            window=key.window,
            window_start=key.window_start,
        )

    @property
    def key(self) -> SpendKey:
        """The row this entry adds to.

        Returns:
            Its key.
        """
        return SpendKey(
            scope_kind=self.scope_kind,
            scope_id=self.scope_id,
            window=self.window,
            window_start=self.window_start,
        )

    @property
    def tokens(self) -> int:
        """Count the tokens token budgets limit: both directions, of models that cost something.

        Returns:
            Input plus output tokens, less those of ``local`` models.
        """
        return self.input_tokens + self.output_tokens - self.local_tokens

    def plus(self, other: SpendEntry) -> SpendEntry:
        """Add another entry's counters to these (the same row).

        Args:
            other: The usage to add.

        Returns:
            The sums, without a replay token.
        """
        return replace(
            self,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            requests=self.requests + other.requests,
            usd_micros=self.usd_micros + other.usd_micros,
            unpriced=self.unpriced + other.unpriced,
            local_tokens=self.local_tokens + other.local_tokens,
            token=None,
        )
