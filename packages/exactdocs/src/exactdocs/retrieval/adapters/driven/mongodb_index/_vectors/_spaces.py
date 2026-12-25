"""The collections of the spaces: named, counted, and emptied of versions and chunks."""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from bson.binary import Binary

from exactdocs.retrieval.adapters.driven.mongodb_index._documents import (
    Document,
    float32_vector,
    index_dimensions,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._index import MongoIndex
from exactdocs.retrieval.constants._search_servers import (
    MONGODB_CANDIDATES_FACTOR,
    MONGODB_MAX_CANDIDATES,
    MONGODB_MIN_CANDIDATES,
    MONGODB_SPACE,
    MONGODB_VECTOR_INDEX,
)
from exactdocs.retrieval.models import ChunkId, EmbeddingSpaceId, HeldVersion


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoSpaces(MongoIndex):
    """What ``MongoVectorBackend`` does with the vectors its spaces already hold."""

    exact: bool = False
    """``vector_search = "exact"``: a full scan of the filtered vectors instead of HNSW."""
    _spaces_dimensions: dict[str, int] = field(default_factory=dict, init=False)
    """The dimensions of each space collection's vector index seen so far, by collection."""

    @property
    def words(self) -> bool:
        """Whether a space's documents carry the words too (native hybrid)."""
        return False

    def _collection(self, space_id: EmbeddingSpaceId) -> str:
        """Name a space's collection.

        Args:
            space_id: The space.

        Returns:
            ``<collection>.space<id>``.
        """
        return f"{self.collection}{MONGODB_SPACE}{space_id}"

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some documents of a version in a space, and wait until its indexes forget them.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        if chunk_ids:
            where = {"manifest_id": manifest_id, "chunk_id": {"$in": sorted(chunk_ids)}}
            await self._forget(self._collection(space_id), where)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every document of these versions in every space.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        where = {"manifest_id": {"$in": sorted(manifest_ids)}}
        for collection in await self._spaces():
            await self._forget(collection, where)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop a space's collection, with its search indexes.

        Args:
            space_id: The space.
        """
        collection = self._collection(space_id)
        await self._call(self._db.drop_collection(collection))
        self._spaces_dimensions.pop(collection, None)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the documents per version in a space's collection.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self._held(self._collection(space_id), library)

    def _vector_stage(
        self, query: Sequence[float] | Binary, where: Document, limit: int, *, exact: bool = False
    ) -> Document:
        """Build a ``$vectorSearch`` stage.

        Args:
            query: The query's vector.
            where: The pre-filter.
            limit: How many hits.
            exact: A full scan, whatever ``vector_search`` says.

        Returns:
            The stage's body.
        """
        vector = query if isinstance(query, Binary) else float32_vector(query)
        stage: Document = {
            "index": MONGODB_VECTOR_INDEX,
            "path": "vector",
            "queryVector": vector,
            "limit": limit,
            "filter": where,
        }
        if exact or self.exact:
            return stage | {"exact": True}
        candidates = max(limit * MONGODB_CANDIDATES_FACTOR, MONGODB_MIN_CANDIDATES)
        return stage | {"numCandidates": min(candidates, MONGODB_MAX_CANDIDATES)}

    async def _vector_count(
        self, collection: str, probe: Binary, where: Document, limit: int
    ) -> int:
        """Count what a space's vector index returns for a filter (a full scan of it).

        Args:
            collection: The space's collection.
            probe: Any vector of the space's dimensions.
            where: The pre-filter.
            limit: The most to count.

        Returns:
            How many it returns, at most ``limit``.
        """
        stage = self._vector_stage(probe, where, min(limit, MONGODB_MAX_CANDIDATES), exact=True)
        rows = await self._aggregate(
            collection, [{"$vectorSearch": stage}, {"$project": {"_id": 1}}]
        )
        return len(rows)

    async def _forget(self, collection: str, where: Document) -> None:
        """Delete documents of a space's collection, and wait until its indexes return none.

        Args:
            collection: The space's collection.
            where: The documents (MQL on ``manifest_id`` and ``chunk_id``).
        """
        await self._delete(collection, where)
        dimensions = self._spaces_dimensions.get(collection)
        if dimensions is None:
            found = (await self._indexes(self._db[collection])).get(MONGODB_VECTOR_INDEX)
            dimensions = index_dimensions(found) if found is not None else None
        if not dimensions:
            return  # no vector index: nothing to wait for
        self._spaces_dimensions[collection] = dimensions
        probe = float32_vector([1.0] + [0.0] * (dimensions - 1))
        if "chunk_id" in where:  # some chunks of one version
            text: Document = {
                "compound": {
                    "filter": [
                        {"equals": {"path": "manifest_id", "value": where["manifest_id"]}},
                        {"in": {"path": "chunk_id", "value": where["chunk_id"]["$in"]}},
                    ]
                }
            }
        else:  # whole versions
            text = {"in": {"path": "manifest_id", "value": where["manifest_id"]["$in"]}}

        async def gone() -> bool:
            """Tell whether the space's indexes return none of them.

            Returns:
                True when they return none.
            """
            if await self._vector_count(collection, probe, where, 1):
                return False
            return not self.words or await self._text_count(collection, text) == 0

        await self._until(gone, f"the search indexes of {collection!r}")

    async def _spaces(self) -> list[str]:
        """List the spaces' collections.

        Returns:
            Their names.
        """
        pattern = f"^{re.escape(self.collection + MONGODB_SPACE)}[0-9]+$"
        names = await self._call(
            self._db.list_collection_names(filter={"name": {"$regex": pattern}})
        )
        return sorted(names)
