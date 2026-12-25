"""What the file engine uses of a ``libsql`` cursor."""

from collections.abc import Sequence
from typing import Any, Protocol


class Cursor(Protocol):
    """What the backend uses of a ``libsql`` cursor (DB-API)."""

    def execute(self, sql: str, parameters: Sequence[object], /) -> Cursor:
        """Run one statement.

        Args:
            sql: The statement.
            parameters: Its positional arguments.

        Returns:
            The cursor, holding the rows.
        """
        ...

    def fetchall(self) -> list[Sequence[Any]] | None:
        """Return every row of the last statement.

        Returns:
            The rows; ``None`` after a statement that returns none (``libsql`` does that).
        """
        ...
