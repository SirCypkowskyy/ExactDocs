"""Lifecycle of external index backends."""

from typing import Protocol


class IndexBackend(Protocol):
    """What every external index backend has: a name, and a connection opened at start.

    An adapter is one module in ``adapters/driven`` (its client library behind an optional
    extra), registered in ``bootstrap/indexes/backends.py``, passing the shared contract suites
    (``tests/retrieval/test_search_index.py``, ``test_vector_index.py``,
    ``test_index_backends.py``). It holds derived data only: everything in it is rebuilt from
    the database by ``exactdocs index rebuild``.
    """

    @property
    def name(self) -> str:
        """The backend's registered name (``memory``, ``qdrant``...), for messages."""
        ...

    async def open(self) -> None:
        """Connect and check the backend answers; called once when the instance starts.

        Raises:
            IndexBackendUnavailableError: It cannot be reached (startup then fails, naming it).
        """
        ...

    async def close(self) -> None:
        """Release the connection; called once when the instance stops."""
        ...
