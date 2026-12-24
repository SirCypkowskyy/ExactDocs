"""The counters requests are added to, until they are written."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import date

from exactdocs.usage.constants import MAX_PENDING_COUNTS, NO_LIBRARY
from exactdocs.usage.models._operations import Operation


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageKey:
    """One stored counter: a UTC day, an account, a token, a library and an operation."""

    day: date
    """The UTC day the requests were served on."""
    account: str
    """The account that made them, or ``NO_ACCOUNT``."""
    token: str
    """The API token they carried, or ``NO_TOKEN``."""
    library: str
    """The library they were about (lower-case), or ``NO_LIBRARY``."""
    operation: Operation
    """What they did."""


def counted_library(libraries: Collection[str]) -> str:
    """Return the library an operation is counted to: its one library, or ``NO_LIBRARY``.

    A search or an answer over several libraries (or all of them) counts once, to no library:
    it is in the person's and the instance's totals, and on no library's row.

    Args:
        libraries: The libraries the operation was about, any letter case.

    Returns:
        The one library, lower-case, or ``NO_LIBRARY``.
    """
    distinct = {library.casefold() for library in libraries if library}
    return next(iter(distinct)) if len(distinct) == 1 else NO_LIBRARY


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- an accumulator
class UsageTally:
    """Counts added up in memory until they are written: requests never wait for the database.

    It holds at most ``limit`` distinct counters; a new one past that is dropped and counted in
    ``dropped`` (only while writes keep failing). Everything runs on one event loop, and no
    method awaits, so each call is atomic.
    """

    limit: int = MAX_PENDING_COUNTS
    """Most distinct counters held."""
    counts: dict[UsageKey, int] = field(default_factory=dict)
    """The pending counts, by counter."""
    dropped: int = 0
    """Counts lost since the last ``take``: their counter did not fit."""

    def add(self, key: UsageKey, count: int = 1) -> None:
        """Count requests.

        Args:
            key: The counter.
            count: How many requests.
        """
        if key in self.counts or len(self.counts) < self.limit:
            self.counts[key] = self.counts.get(key, 0) + count
        else:
            self.dropped += count

    def take(self) -> tuple[dict[UsageKey, int], int]:
        """Hand over every pending count, and how many were dropped, and start again empty.

        Returns:
            The pending counts, and the number dropped since the last call.
        """
        taken, dropped = self.counts, self.dropped
        self.counts, self.dropped = {}, 0
        return taken, dropped

    def put_back(self, counts: Mapping[UsageKey, int]) -> None:
        """Put back counts that could not be written, to be written with the next ones.

        Args:
            counts: The counts taken.
        """
        for key, count in counts.items():
            self.add(key, count)
