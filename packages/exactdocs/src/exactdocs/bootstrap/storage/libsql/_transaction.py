"""What a cursor needs to know about its connection's transaction."""

from typing import Protocol


class TransactionState(Protocol):
    """What a cursor asks of its connection (``Connection``, which opens the cursors)."""

    @property
    def in_transaction(self) -> bool:
        """Whether a transaction is open, as the server last said."""
