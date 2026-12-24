"""The client, and the collections and search indexes reached through it."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field

from pymongo import AsyncMongoClient, ReplaceOne
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import CollectionInvalid, OperationFailure, PyMongoError
from pymongo.operations import SearchIndexModel

from exactdocs.retrieval.adapters.driven.mongodb_index._documents import Document
from exactdocs.retrieval.adapters.driven.mongodb_index._errors import failure_reason
from exactdocs.retrieval.adapters.driven.mongodb_index._queries import any_word, row_hit
from exactdocs.retrieval.constants._search_servers import (
    MONGODB_BACKEND,
    MONGODB_INDEX_EXISTS,
    MONGODB_POLL_SECONDS,
    MONGODB_SEARCH_INDEX,
    MONGODB_WRITE_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import BackendHit, HeldVersion, TagFilter

type Connect = Callable[[], AsyncMongoClient[Document]]


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoIndex:
    """What both backends share: the client, the collections, the index waits."""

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

    async def _ensure(
        self,
        collection: str,
        wanted: Mapping[str, tuple[str, Document]],
        check: Callable[[str, Document], None],
    ) -> None:
        """Make the collection and its search indexes when missing, and wait until queryable.

        Args:
            collection: The collection.
            wanted: Each index's type (``search``, ``vectorSearch``) and definition, by name.
            check: Refuses an existing index that cannot serve (its name and description).

        Raises:
            IndexBackendUnavailableError: The server refused, or the indexes did not become
                queryable within ``index_timeout``.
        """
        target = self._db[collection]
        existing = await self._indexes(target)
        for name in wanted.keys() & existing.keys():
            check(name, existing[name])
        missing = [n for n in wanted if n not in existing]
        if missing:
            await self._prepare(collection)
            models = [
                SearchIndexModel(definition=wanted[n][1], name=n, type=wanted[n][0])
                for n in missing
            ]
            try:
                await target.create_search_indexes(models)
            except OperationFailure as error:
                if error.code != MONGODB_INDEX_EXISTS:  # another write made it first
                    reason = failure_reason(error, self.hidden)
                    raise IndexBackendUnavailableError(self.name, reason) from error
            except PyMongoError as error:
                raise IndexBackendUnavailableError(
                    self.name, failure_reason(error, self.hidden)
                ) from error
        elif all(existing[n].get("queryable") for n in wanted):
            return

        async def queryable() -> bool:
            """Tell whether every wanted index answers queries.

            Returns:
                True when they all do.

            Raises:
                IndexBackendUnavailableError: An index failed to build.
            """
            found = await self._indexes(target)
            for name in wanted:
                if found.get(name, {}).get("status") == "FAILED":
                    message = f"the search index {name!r} of {collection!r} failed to build"
                    raise IndexBackendUnavailableError(self.name, message)
            return all(found.get(n, {}).get("queryable") for n in wanted)

        await self._until(queryable, f"the search indexes of {collection!r}")

    async def _prepare(self, collection: str) -> None:
        """Create the collection (a search index needs one) and its lookup indexes.

        Args:
            collection: The collection.

        Raises:
            IndexBackendUnavailableError: The server refused.
        """
        try:
            await self._db.create_collection(collection, check_exists=True)
        except CollectionInvalid:
            pass  # already there
        except PyMongoError as error:
            raise IndexBackendUnavailableError(
                self.name, failure_reason(error, self.hidden)
            ) from error
        target = self._db[collection]
        await self._call(target.create_index([("manifest_id", 1), ("chunk_id", 1)]))
        await self._call(target.create_index([("library", 1), ("manifest_id", 1)]))

    async def _indexes(self, target: AsyncCollection[Document]) -> dict[str, Document]:
        """List a collection's search indexes.

        Args:
            target: The collection.

        Returns:
            Each index's description, by name; none for a collection that does not exist.
        """

        async def listed() -> list[Document]:
            """List them.

            Returns:
                The descriptions.
            """
            cursor = await target.list_search_indexes()
            return [dict(index) for index in await cursor.to_list()]

        return {str(i["name"]): i for i in await self._call(listed())}

    async def _until(self, done: Callable[[], Awaitable[bool]], what: str) -> None:
        """Wait until ``done`` says so, looking less and less often, up to ``index_timeout``.

        Args:
            done: Tells whether the wait is over.
            what: What is waited for, for the error.

        Raises:
            IndexBackendUnavailableError: It did not happen in time.
        """
        deadline = time.monotonic() + self.index_timeout
        pause, longest = MONGODB_POLL_SECONDS
        while not await done():
            if time.monotonic() >= deadline:
                message = f"{what} did not catch up within {self.index_timeout:g} s"
                raise IndexBackendUnavailableError(self.name, message)
            await asyncio.sleep(pause)
            pause = min(pause * 2, longest)

    async def _write(self, collection: str, documents: Sequence[Document]) -> None:
        """Add or replace documents, by ``_id``.

        Args:
            collection: The collection.
            documents: The documents.
        """
        target = self._db[collection]
        for start in range(0, len(documents), MONGODB_WRITE_BATCH):
            batch = documents[start : start + MONGODB_WRITE_BATCH]
            replaced = [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in batch]
            await self._call(target.bulk_write(replaced, ordered=False))

    async def _delete(self, collection: str, where: Document) -> None:
        """Delete the documents that match.

        Args:
            collection: The collection.
            where: The filter (MQL).
        """
        await self._call(self._db[collection].delete_many(where))

    async def _text_count(self, collection: str, operator: Document) -> int:
        """Count what the collection's search index returns for an operator.

        Args:
            collection: The collection.
            operator: The ``$searchMeta`` operator.

        Returns:
            The exact count.
        """
        meta = {"index": MONGODB_SEARCH_INDEX, "count": {"type": "total"}} | operator
        rows = await self._aggregate(collection, [{"$searchMeta": meta}])
        return int(rows[0]["count"]["total"]) if rows else 0

    async def _held(self, collection: str, library: str | None) -> list[HeldVersion]:
        """Count a collection's documents per version (in the collection itself, not an index).

        Args:
            collection: The collection.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID.
        """
        where = [{"$match": {"library": library}}] if library is not None else []
        group = {"_id": "$manifest_id", "library": {"$first": "$library"}, "n": {"$sum": 1}}
        rows = await self._aggregate(collection, [*where, {"$group": group}, {"$sort": {"_id": 1}}])
        return [
            HeldVersion(manifest_id=str(r["_id"]), library=str(r["library"]), entries=int(r["n"]))
            for r in rows
        ]

    async def _search(
        self,
        collection: str,
        manifest_ids: Sequence[str],
        terms: Sequence[str],
        tag_filter: TagFilter,
        limit: int,
    ) -> list[BackendHit]:
        """Rank a collection's matching documents with BM25, best first.

        Ties are ordered by chunk ID, then manifest ID, by the search index itself.

        Args:
            collection: The collection.
            manifest_ids: The versions searched.
            terms: The query's terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits.
        """
        if not manifest_ids or not terms or limit < 1:
            return []
        order = {"score": {"$meta": "searchScore", "order": -1}, "chunk_id": 1, "manifest_id": 1}
        stage = {"index": MONGODB_SEARCH_INDEX, "sort": order} | any_word(
            manifest_ids, terms, tag_filter
        )
        shown = {"_id": 0, "manifest_id": 1, "chunk_id": 1, "score": {"$meta": "searchScore"}}
        rows = await self._aggregate(
            collection, [{"$search": stage}, {"$limit": limit}, {"$project": shown}]
        )
        return [row_hit(r) for r in rows]
