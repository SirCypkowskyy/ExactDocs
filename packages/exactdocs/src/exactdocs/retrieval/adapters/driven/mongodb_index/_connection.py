"""The client: opened, asked and closed."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from exactdocs.retrieval.adapters.driven.mongodb_index._documents import Document
from exactdocs.retrieval.adapters.driven.mongodb_index._errors import failure_reason
from exactdocs.retrieval.constants._search_servers import MONGODB_BACKEND
from exactdocs.retrieval.errors import IndexBackendUnavailableError

type Connect = Callable[[], AsyncMongoClient[Document]]


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoConnection:
    """The open client of ``MongoIndex``, and how its failures are told."""

    connect: Connect
    """Makes a client of the configured server (no connection made yet)."""
    database: str
    """The ``database`` option."""
    collection: str
    """The ``collection`` option: the search collection, and the spaces' collections' prefix."""
    index_timeout: float
    """The ``index_timeout`` option, in seconds."""
    hidden: tuple[str, ...] = field(default=(), repr=False)
    """The secrets (the password) no message ever repeats; never in the ``repr``."""
    name: str = MONGODB_BACKEND
    """The registered name."""
    _client: AsyncMongoClient[Document] | None = field(default=None, init=False)
    """The client, from ``open`` to ``close``."""

    async def open(self) -> None:
        """Connect and check the server answers (a ``ping``).

        Raises:
            IndexBackendUnavailableError: The connection string is invalid, or the server does
                not answer or refuses the credentials.
        """
        try:
            self._client = self.connect()
        except PyMongoError as error:
            raise IndexBackendUnavailableError(
                self.name, failure_reason(error, self.hidden)
            ) from error
        await self._call(self._client.admin.command("ping"))

    async def close(self) -> None:
        """Release the client."""
        if self._client is not None:
            client, self._client = self._client, None
            await client.close()

    @property
    def _db(self) -> AsyncDatabase[Document]:
        """The database.

        Raises:
            IndexBackendUnavailableError: The backend was not opened.
        """
        if self._client is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        return self._client[self.database]

    async def _call[T](self, call: Awaitable[T]) -> T:
        """Await a client call, turning its failures into the port's error.

        Args:
            call: The call.

        Returns:
            Its result.

        Raises:
            IndexBackendUnavailableError: The server did not answer or refused it.
        """
        try:
            return await call
        except PyMongoError as error:
            raise IndexBackendUnavailableError(
                self.name, failure_reason(error, self.hidden)
            ) from error

    async def _aggregate(self, collection: str, pipeline: list[Document]) -> list[Document]:
        """Run an aggregation and read every row.

        Args:
            collection: The collection.
            pipeline: The stages.

        Returns:
            The rows; none for a collection that does not exist.
        """

        async def rows() -> list[Document]:
            """Run it.

            Returns:
                The rows.
            """
            cursor = await self._db[collection].aggregate(pipeline)
            return [dict(row) for row in await cursor.to_list()]

        return await self._call(rows())
