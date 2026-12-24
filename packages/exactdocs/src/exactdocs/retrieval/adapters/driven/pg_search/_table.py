"""What the BM25 index needs of the adapter that writes its rows."""

from typing import Protocol

from exactdocs.retrieval.models import ChunkSet, RebuiltIndex, SearchIndexState


class SearchTable(Protocol):
    """The rows the BM25 index is built on: PostgreSQL's ``retrieval_search``, kept by its adapter.

    ``build_next`` fills ``retrieval_search_next`` beside it; ``swap`` replaces the table with it.
    """

    async def index(self, chunk_set: ChunkSet) -> None:
        """Add the rows of a stored chunk set that has none yet.

        Args:
            chunk_set: A stored chunk set.
        """
        ...

    async def state(self) -> SearchIndexState:
        """Return the format the rows were written in, and the one this build writes.

        Returns:
            Both formats.
        """
        ...

    async def build_next(self) -> None:
        """Fill ``retrieval_search_next`` with the rows of every stored chunk."""
        ...

    async def swap(self) -> RebuiltIndex:
        """Add what was stored meanwhile, then replace ``retrieval_search`` in one transaction.

        Returns:
            The format written and the number of rows.
        """
        ...
