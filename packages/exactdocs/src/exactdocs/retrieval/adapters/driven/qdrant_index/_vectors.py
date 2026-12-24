"""The vector backend: points written to a space's collection, and the search."""

from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass
from http import HTTPStatus

from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from qdrant_client.http.models import QueryResponse

from exactdocs.retrieval.adapters.driven.qdrant_index._coverage import QdrantCoverage
from exactdocs.retrieval.adapters.driven.qdrant_index._errors import reason_for
from exactdocs.retrieval.adapters.driven.qdrant_index._points import point_id, words_vector
from exactdocs.retrieval.adapters.driven.qdrant_index._queries import search_filter
from exactdocs.retrieval.constants._vector_databases import (
    QDRANT_DENSE_VECTOR,
    QDRANT_SPARSE_VECTOR,
    QDRANT_UPSERT_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class QdrantVectorBackend(QdrantCoverage):
    """Implements ``ports.driven.VectorBackend`` over Qdrant: one collection per space."""

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' points in the space's collection (created when missing).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        del manifest  # every entry names its manifest
        points = [self._point(e) for e in entries if e.vector is not None]
        if not points:
            return
        collection = await self._collection_for(space)
        if not await self._upsert(collection, points):  # dropped elsewhere since: create it again
            await self._upsert(await self._collection_for(space), points, again=False)

    async def _upsert(
        self, collection: str, points: Sequence[models.PointStruct], *, again: bool = True
    ) -> bool:
        """Write points, a batch at a time.

        Args:
            collection: The collection.
            points: The points.
            again: Whether the caller creates the collection and calls again when it is gone.

        Returns:
            False when the collection is gone (and ``again``), True once written.

        Raises:
            IndexBackendUnavailableError: Qdrant did not take them.
        """
        client = self._open()
        for start in range(0, len(points), QDRANT_UPSERT_BATCH):
            batch = points[start : start + QDRANT_UPSERT_BATCH]
            try:
                await client.upsert(collection, points=batch, wait=True)
            except UnexpectedResponse as error:
                if error.status_code == HTTPStatus.NOT_FOUND:
                    self._forget(collection)
                    if again:
                        return False
                raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
            except (ResponseHandlingException, OSError) as error:
                raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
        return True

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some points of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        collection = self._name(space_id)
        if not chunk_ids or not await self._exists(collection):
            return
        ids: list[models.ExtendedPointId] = [point_id(manifest_id, c) for c in chunk_ids]
        selector = models.PointIdsList(points=ids)
        await self._call(self._open().delete(collection, points_selector=selector, wait=True))

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every point of these versions, in every space's collection.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        selector = models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="manifest_id", match=models.MatchAny(any=list(manifest_ids))
                    )
                ]
            )
        )
        client = self._open()
        for collection in await self._collections():
            await self._call(client.delete(collection, points_selector=selector, wait=True))

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Ask Qdrant for the versions' points nearest to the query, filtered server-side.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries with their cosine distances, nearest first; ties by chunk ID.
        """
        if not manifest_ids or limit < 1:
            return []
        found = await self._points(
            self._name(space.id),
            lambda client, collection: client.query_points(
                collection,
                query=[float(v) for v in query],
                using=QDRANT_DENSE_VECTOR,
                query_filter=search_filter(manifest_ids, tag_filter),
                limit=limit,
                with_payload=["manifest_id", "chunk_id"],
            ),
        )
        wanted = set(manifest_ids)
        hits = [
            BackendNeighbour(
                manifest_id=str(payload["manifest_id"]),
                chunk_id=ChunkId(str(payload["chunk_id"])),
                distance=min(2.0, max(0.0, 1.0 - point.score)),
            )
            for point in found
            if (payload := point.payload or {}).get("manifest_id") in wanted
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits

    def _point(self, entry: IndexEntry) -> models.PointStruct:
        """Make an entry's point: its vectors and the payload searches filter on.

        Args:
            entry: The entry, with a vector.

        Returns:
            The point.
        """
        vector: dict[str, models.Vector] = {QDRANT_DENSE_VECTOR: list(entry.vector or ())}
        words = words_vector(entry.heading_path, entry.content) if self.hybrid_words else None
        if words is not None and words.indices:
            vector[QDRANT_SPARSE_VECTOR] = words
        return models.PointStruct(
            id=point_id(entry.manifest_id, entry.chunk_id),
            vector=vector,
            payload={
                "manifest_id": entry.manifest_id,
                "library": entry.library,
                "version_id": entry.version_id,
                "chunk_id": entry.chunk_id,
                "article_path": entry.article_path,
                "heading_path": list(entry.heading_path),
                "tags": list(entry.tags),
            },
        )

    async def _points(
        self,
        collection: str,
        ask: Callable[[AsyncQdrantClient, str], Awaitable[QueryResponse]],
    ) -> list[models.ScoredPoint]:
        """Run a query on a collection; a missing one (never made, or dropped) holds nothing.

        Args:
            collection: The collection.
            ask: Sends the query, given the client and the collection.

        Returns:
            The points found, best first.

        Raises:
            IndexBackendUnavailableError: Qdrant did not answer.
        """
        if not await self._exists(collection):
            return []
        try:
            return (await ask(self._open(), collection)).points
        except UnexpectedResponse as error:
            if error.status_code == HTTPStatus.NOT_FOUND:
                self._forget(collection)
                return []
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
        except (ResponseHandlingException, OSError) as error:
            raise IndexBackendUnavailableError(self.name, reason_for(error)) from error
