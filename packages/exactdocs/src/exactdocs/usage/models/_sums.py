"""Sums of the stored counts: which ones, and by what."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from exactdocs.usage.models._operations import Operation


class Dimension(StrEnum):
    """A column the stored counts can be summed by."""

    DAY = "day"
    """The UTC day."""
    ACCOUNT = "account"
    """The account (``NO_ACCOUNT`` when no person made the request)."""
    CREDENTIAL = "token"
    """The API token (``NO_TOKEN`` for a session)."""
    LIBRARY = "library"
    """The library (``NO_LIBRARY`` for an operation over several)."""
    OPERATION = "operation"
    """The operation."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageSelection:
    """Which stored counts to sum, and by what."""

    first: date
    """The first day."""
    last: date
    """The last day (included)."""
    by: frozenset[Dimension] = frozenset()
    """The columns to sum by; none: one grand total."""
    account: str | None = None
    """Only this account's counts."""
    library: str | None = None
    """Only this library's counts (lower-case)."""
    operation: Operation | None = None
    """Only this operation's counts."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageSum:
    """The sum of the stored counts that share the selected columns.

    A column the selection did not sum by is ``None``.
    """

    count: int
    """The sum."""
    day: date | None = None
    """The day."""
    account: str | None = None
    """The account."""
    token: str | None = None
    """The token."""
    library: str | None = None
    """The library."""
    operation: Operation | None = None
    """The operation."""
