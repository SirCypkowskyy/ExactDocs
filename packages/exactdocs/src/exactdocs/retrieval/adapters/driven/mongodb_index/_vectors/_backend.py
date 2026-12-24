"""The vector backend: written to and searched, a collection per space."""

import re
import secrets
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from bson.binary import Binary

from exactdocs.retrieval.adapters.driven.mongodb_index._connection import MongoIndex
from exactdocs.retrieval.adapters.driven.mongodb_index._documents import (
    Document,
    entry_document,
    float32_vector,
    index_dimensions,
    search_definition,
    text_fields,
    vector_definition,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._queries import vector_filter
from exactdocs.retrieval.constants._search_servers import (
    MONGODB_CANDIDATES_FACTOR,
    MONGODB_MAX_CANDIDATES,
    MONGODB_MIN_CANDIDATES,
    MONGODB_SEARCH_INDEX,
    MONGODB_SPACE,
    MONGODB_TIE_MARGIN,
    MONGODB_VECTOR_INDEX,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    VectorMetric,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoVectorBackend(MongoIndex):
    """Implements ``ports.driven.VectorBackend`` over Atlas Vector Search, by space."""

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

    def _wanted(self, dimensions: int) -> dict[str, tuple[str, Document]]:
        """Return the search indexes a space's collection needs.

        Args:
            dimensions: The space's dimensions.

        Returns:
            Each index's type and definition, by name.
        """
        wanted = {MONGODB_VECTOR_INDEX: ("vectorSearch", vector_definition(dimensions))}
        if self.words:
            wanted[MONGODB_SEARCH_INDEX] = ("search", search_definition())
        return wanted

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' documents in the space's collection.

        The collection and its search indexes are made when missing; the put returns once the
        indexes return every document written.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.

        Raises:
            IndexBackendUnavailableError: The space's metric is not cosine, the collection's
                vector index has other dimensions, or the server did not take the entries.
        """
        del manifest  # every entry names its manifest
        if space.spec.metric is not VectorMetric.COSINE:
            message = f"the {space.spec.metric} metric is not supported (cosine only)"
            raise IndexBackendUnavailableError(self.name, message)
        with_vectors = [e for e in entries if e.vector is not None]
        if not with_vectors:
            return
        collection = self._collection(space.id)
        dimensions = space.spec.dimensions

        def check(name: str, index: Document) -> None:
            """Refuse a vector index of other dimensions (another instance's collection).

            Args:
                name: The index.
                index: Its description.

            Raises:
                IndexBackendUnavailableError: Its dimensions are not the space's.
            """
            found = index_dimensions(index) if name == MONGODB_VECTOR_INDEX else dimensions
            if found != dimensions:
                message = (
                    f"the collection {collection!r} has a vector index of {found} dimensions, not"
                    f" {dimensions}: set another collection, or drop it"
                )
                raise IndexBackendUnavailableError(self.name, message)

        await self._ensure(collection, self._wanted(dimensions), check)
        self._spaces_dimensions[collection] = dimensions
        write_id = secrets.token_hex(8)
        documents: dict[tuple[str, str], Document] = {}
        for e in with_vectors:
            document = entry_document(e, write_id) | {"vector": float32_vector(e.vector or ())}
            documents[e.manifest_id, e.chunk_id] = document | (text_fields(e) if self.words else {})
        await self._write(collection, list(documents.values()))
        marked = {"write_id": {"$eq": write_id}}
        probe = next(iter(documents.values()))["vector"]

        async def returned() -> bool:
            """Tell whether the space's indexes return every document written.

            Returns:
                True when they do.
            """
            found = await self._vector_count(collection, probe, marked, len(documents))
            if found < len(documents):
                return False
            if not self.words:
                return True
            mark = {"equals": {"path": "write_id", "value": write_id}}
            return await self._text_count(collection, mark) >= len(documents)

        await self._until(returned, f"the search indexes of {collection!r}")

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

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Find the versions' vectors nearest the query, filtered in MongoDB before ranking.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries with their cosine distances; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit < 1:
            return []
        wanted = min(limit + MONGODB_TIE_MARGIN, MONGODB_MAX_CANDIDATES)
        stage = self._vector_stage(query, vector_filter(manifest_ids, tag_filter), wanted)
        shown = {"_id": 0, "manifest_id": 1, "chunk_id": 1, "score": {"$meta": "vectorSearchScore"}}
        rows = await self._aggregate(
            self._collection(space.id), [{"$vectorSearch": stage}, {"$project": shown}]
        )
        # The score of a cosine index is (1 + cosine) / 2: the distance is 2 - 2 * score.
        found = [
            BackendNeighbour(
                manifest_id=str(r["manifest_id"]),
                chunk_id=ChunkId(str(r["chunk_id"])),
                distance=min(2.0, max(0.0, 2.0 - 2.0 * float(r["score"]))),
            )
            for r in rows
        ]
        found.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return found[:limit]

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
