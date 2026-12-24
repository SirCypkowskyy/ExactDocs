"""The vector backend: written to and searched, a collection per space."""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass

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
from exactdocs.retrieval.adapters.driven.mongodb_index._vectors._spaces import MongoSpaces
from exactdocs.retrieval.constants._search_servers import (
    MONGODB_MAX_CANDIDATES,
    MONGODB_SEARCH_INDEX,
    MONGODB_TIE_MARGIN,
    MONGODB_VECTOR_INDEX,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    VectorMetric,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoVectorBackend(MongoSpaces):
    """Implements ``ports.driven.VectorBackend`` over Atlas Vector Search, by space."""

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
