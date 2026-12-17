"""A search span that records nothing."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class UntracedSpan:
    """Implements ``ports.driven.SearchSpan`` by recording nothing."""

    def answered_by(self, mode: str) -> None:
        """Record nothing.

        Args:
            mode: The mode that answered.
        """
        del mode
