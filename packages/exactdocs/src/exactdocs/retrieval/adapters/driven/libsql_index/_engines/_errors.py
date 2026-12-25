"""A statement libSQL refused."""

from exactdocs.retrieval.constants._embedded import LIBSQL_BACKEND
from exactdocs.retrieval.errors import IndexBackendUnavailableError


class StatementError(IndexBackendUnavailableError):
    """A statement failed; ``missing_table`` when it named a table that is not there."""

    def __init__(self, message: str) -> None:
        """Keep libSQL's message (it names SQL objects, never a credential).

        Args:
            message: libSQL's message.
        """
        super().__init__(LIBSQL_BACKEND, message)
        self.missing_table = "no such table" in message
