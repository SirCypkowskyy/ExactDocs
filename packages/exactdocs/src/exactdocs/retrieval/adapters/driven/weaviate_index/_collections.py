"""The collections: made when missing, written, counted and queried."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, cast

from weaviate.classes.aggregate import GroupByAggregate
from weaviate.classes.config import Configure, StopwordsPreset, VectorDistances
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter
from weaviate.collections.classes.filters import _Filters
from weaviate.exceptions import WeaviateBaseError

from exactdocs.retrieval.adapters.driven.weaviate_index._connection import WeaviateConnection
from exactdocs.retrieval.adapters.driven.weaviate_index._errors import reason_for
from exactdocs.retrieval.adapters.driven.weaviate_index._schema import collection_schema
from exactdocs.retrieval.constants._search_servers import (
    WEAVIATE_DELETE_ROUNDS,
    WEAVIATE_GROUP_LIMIT,
    WEAVIATE_HELD_SEPARATOR,
    WEAVIATE_INSERT_BATCH,
    WEAVIATE_VECTOR_NAME,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import HeldVersion


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class WeaviateCollections(WeaviateConnection):
    """The connection and collection handling both Weaviate backends share."""

    def _named(self, suffix: str) -> str:
        """Return a collection's name, as Weaviate keeps it (the first letter upper case).

        Args:
            suffix: What follows the ``collection`` option.

        Returns:
            The name.
        """
        return f"{self.collection[:1].upper()}{self.collection[1:]}{suffix}"

    async def _exists(self, collection: str) -> bool:
        """Tell whether a collection exists (remembered once seen).

        Args:
            collection: The collection.

        Returns:
            True when it exists.
        """
        if collection in self._known:
            return True
        found = await self._call(self._open().collections.exists(collection))
        if found:
            self._known.add(collection)
        return found

    async def _ensure(self, collection: str, distance: VectorDistances | None) -> None:
        """Create a collection when it is missing (asked on every write).

        Weaviate's auto-schema would otherwise make one with its own types, should it have been
        dropped behind ExactDocs' back.

        Args:
            collection: The collection.
            distance: Its vectors' distance; ``None`` for the search index (no vectors).

        Raises:
            IndexBackendUnavailableError: Weaviate did not create it (one that another process
                created meanwhile is fine).
        """
        client = self._open()
        async with self._setting_up:
            if await self._call(client.collections.exists(collection)):
                self._known.add(collection)
                return
            index = (
                Configure.VectorIndex.flat()
                if distance is None
                else Configure.VectorIndex.hnsw(distance_metric=distance)
            )
            try:
                await self._call(
                    cast(
                        "Awaitable[object]",
                        client.collections.create(
                            collection,
                            description="ExactDocs index (derived data: exactdocs index rebuild)",
                            properties=collection_schema(),
                            vector_config=Configure.Vectors.self_provided(
                                name=WEAVIATE_VECTOR_NAME, vector_index_config=index
                            ),
                            inverted_index_config=Configure.inverted_index(
                                stopwords_preset=StopwordsPreset.NONE, index_property_length=True
                            ),
                        ),
                    )
                )
            except IndexBackendUnavailableError:
                # Another process may have created it meanwhile (Weaviate refuses a second one).
                if not await self._call(client.collections.exists(collection)):
                    raise
            self._known.add(collection)

    async def _insert(self, collection: str, objects: Sequence[DataObject[Any, Any]]) -> None:
        """Write objects, a batch at a time (an object with the same UUID is replaced).

        Args:
            collection: The collection.
            objects: The objects.

        Raises:
            IndexBackendUnavailableError: Weaviate did not take them all.
        """
        data = self._open().collections.use(collection).data
        for start in range(0, len(objects), WEAVIATE_INSERT_BATCH):
            batch = objects[start : start + WEAVIATE_INSERT_BATCH]
            result = await self._call(data.insert_many(batch))
            if result.has_errors:
                self._known.discard(collection)
                first = next(iter(result.errors.values()))
                reason = f"{len(result.errors)} objects refused: {first.message[:200]}"
                raise IndexBackendUnavailableError(self.name, reason)

    async def _delete(self, collection: str, where: _Filters) -> None:
        """Delete every object of a collection a filter matches.

        A batch delete takes the server's ``QUERY_MAXIMUM_RESULTS`` at most, so it is repeated
        until none matches.

        Args:
            collection: The collection.
            where: The filter.

        Raises:
            IndexBackendUnavailableError: Weaviate did not delete them.
        """
        data = self._open().collections.use(collection).data
        for _ in range(WEAVIATE_DELETE_ROUNDS):
            try:
                result = await self._call(data.delete_many(where=where))
            except IndexBackendUnavailableError:
                if await self._gone(collection):  # dropped elsewhere: nothing left to delete
                    return
                raise
            if not result.matches or not result.successful:
                return

    async def _gone(self, collection: str) -> bool:
        """Tell, after a call on a collection failed, whether it no longer exists.

        Args:
            collection: The collection.

        Returns:
            True when it was dropped (it is forgotten); False when it is there.
        """
        self._known.discard(collection)
        return not await self._exists(collection)

    async def _groups(
        self, collection: str, where: _Filters | None, prop: str, limit: int
    ) -> dict[str, int]:
        """Count the objects a filter matches per value of a property.

        Args:
            collection: The collection.
            where: The filter; every object when ``None``.
            prop: The property counted by.
            limit: The most values counted.

        Returns:
            The count of each value held (no zeros).
        """
        found = await self._call(
            self._open()
            .collections.use(collection)
            .aggregate.over_all(
                filters=where,
                group_by=GroupByAggregate(prop=prop, limit=limit),
                total_count=True,
            )
        )
        return {
            str(group.grouped_by.value): group.total_count
            for group in found.groups
            if group.total_count
        }

    async def _held(self, collection: str, library: str | None) -> list[HeldVersion]:
        """List the versions a collection holds objects of, and how many (exact counts).

        Args:
            collection: The collection.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID; empty for a missing collection.

        Raises:
            IndexBackendUnavailableError: Weaviate did not answer.
        """
        if not await self._exists(collection):
            return []
        where = None if library is None else Filter.by_property("library").equal(library)
        try:
            counts = await self._groups(collection, where, "held_key", WEAVIATE_GROUP_LIMIT)
        except IndexBackendUnavailableError:
            if await self._gone(collection):  # dropped elsewhere: it holds nothing
                return []
            raise
        held = []
        for key, entries in counts.items():
            owner, _, manifest_id = key.rpartition(WEAVIATE_HELD_SEPARATOR)
            held.append(HeldVersion(manifest_id=manifest_id, library=owner, entries=entries))
        return sorted(held, key=lambda h: h.manifest_id)

    async def _query[T](self, collection: str, run: Callable[[Any], Awaitable[T]], empty: T) -> T:
        """Run a query on a collection; a missing collection gives ``empty``.

        Args:
            collection: The collection.
            run: Runs the query on the collection's handle.
            empty: The answer when the collection does not exist.

        Returns:
            The query's answer.

        Raises:
            IndexBackendUnavailableError: Weaviate did not answer.
        """
        if not await self._exists(collection):
            return empty
        handle = self._open().collections.use(collection)
        try:
            async with asyncio.timeout(self.deadline):
                return await run(handle)
        except (WeaviateBaseError, OSError, TimeoutError) as error:
            if await self._gone(collection):  # dropped elsewhere since: it holds nothing
                return empty
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
