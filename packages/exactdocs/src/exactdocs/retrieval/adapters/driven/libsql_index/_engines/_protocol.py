"""What the backends use of an engine."""

from collections.abc import Sequence
from typing import Any, Protocol

type Statement = tuple[str, Sequence[object]]
type Row = tuple[Any, ...]


class Engine(Protocol):
    """How the backend reaches libSQL: a server over HTTP, or a local file in this process."""

    async def open(self) -> None:
        """Connect (``IndexBackendUnavailableError`` when it cannot)."""
        ...

    async def close(self) -> None:
        """Release the connection."""
        ...

    async def run(self, statements: Sequence[Statement], *, atomic: bool) -> list[list[Row]]:
        """Run the statements in order, stopping at the first that fails.

        Raises ``IndexBackendUnavailableError`` when libSQL does not answer, ``StatementError``
        when a statement fails.

        Args:
            statements: The SQL and its positional arguments, each.
            atomic: Run them in one write transaction (all or nothing).

        Returns:
            Each statement's rows.
        """
        ...
