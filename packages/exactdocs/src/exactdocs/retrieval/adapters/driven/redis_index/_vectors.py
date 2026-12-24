"""The vector backend: one index per embedding space."""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.redis_index._connection import RedisIndex
from exactdocs.retrieval.adapters.driven.redis_index._hashes import (
    distance_metric,
    index_schema,
    tag_fields,
    text_fields,
    vector_bytes,
)
from exactdocs.retrieval.adapters.driven.redis_index._queries import any_of, version_filter
from exactdocs.retrieval.adapters.driven.redis_index._replies import (
    Row,
    reply_items,
    reply_rows,
    reply_text,
    reply_value,
)
from exactdocs.retrieval.constants._external import EXTERNAL_HIT_MARGIN
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.kinds import RedisVectorAlgorithm
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class RedisVectorBackend(RedisIndex):
    """Implements ``ports.driven.VectorBackend`` over the Query Engine: one index per space."""

    algorithm: RedisVectorAlgorithm = RedisVectorAlgorithm.HNSW
    """``hnsw`` (approximate, the default) or ``flat`` (exact): the ``VECTOR`` field's kind."""

    def _index(self, space_id: EmbeddingSpaceId) -> str:
        """Name a space's index.

        Args:
            space_id: The space.

        Returns:
            ``<prefix>:space<id>``.
        """
        return f"{self.prefix}:space{space_id}"

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' hashes in the space's index (created when missing).

        Args:
            space: The space: its dimensions and metric make the ``VECTOR`` field.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        del manifest  # every entry names its manifest
        written = [e for e in entries if e.vector is not None]
        if not written:
            return
        index = self._index(space.id)
        vector = ["TYPE", "FLOAT32", "DIM", space.spec.dimensions]
        vector += ["DISTANCE_METRIC", distance_metric(space.spec.metric)]
        schema = [*index_schema(text=True), "vector", "VECTOR", self.algorithm.upper(), 6, *vector]
        await self._ensure(index, schema, lambda info: self._check(index, info, space))
        await self._write(
            [(f"{index}:{e.manifest_id}:{e.chunk_id}", self._fields(e)) for e in written]
        )

    def _fields(self, entry: IndexEntry) -> dict[str, str | bytes]:
        """Return an entry's hash: its tags, its vector and (``hybrid``) its words.

        Args:
            entry: The entry, with a vector.

        Returns:
            The fields, by name.
        """
        fields = tag_fields(entry) | {"vector": vector_bytes(entry.vector or ())}
        return fields | text_fields(entry) if self.hybrid_words else fields

    def _check(self, index: str, info: object, space: EmbeddingSpace) -> None:
        """Refuse an existing index whose vectors have other dimensions (another instance's).

        Args:
            index: The index.
            info: ``FT.INFO``'s reply.
            space: The space written.

        Raises:
            IndexBackendUnavailableError: Its ``vector`` field is not of the space's dimensions.
        """
        dimensions = [
            reply_text(reply_value(attribute, "dim"))
            for attribute in reply_items(reply_value(info, "attributes"))
            if reply_text(reply_value(attribute, "attribute")) == "vector"
        ]
        if dimensions != [str(space.spec.dimensions)]:
            reason = (
                f"the index {index!r} does not hold vectors of {space.spec.dimensions} "
                "dimensions: give this instance its own `prefix`"
            )
            raise IndexBackendUnavailableError(self.name, reason)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some hashes of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        if chunk_ids:
            index = self._index(space_id)
            keys = [f"{index}:{manifest_id}:{c}" for c in chunk_ids]
            await self._call(self._open().unlink(*keys))

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every hash of these versions, in every space's index.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        for index in await self._spaces():
            await self._delete_where(index, any_of("manifest_id", manifest_ids))

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop a space's index and its hashes (``FT.DROPINDEX ... DD``); unknown: nothing.

        Args:
            space_id: The space.
        """
        index = self._index(space_id)
        self._ready.discard(index)
        await self._query("FT.DROPINDEX", index, "DD")

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's hashes per version.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held; empty for an unknown space.
        """
        return await self._held(self._index(space_id), library)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Ask Redis for the versions' vectors nearest to the query (KNN, filtered first).

        A few more than ``limit`` are asked for, so ties at the cut go by chunk ID.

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
        rows = await self._knn(space, manifest_ids, query, tag_filter, limit + EXTERNAL_HIT_MARGIN)
        hits = [
            BackendNeighbour(
                manifest_id=row["manifest_id"],
                chunk_id=ChunkId(row["chunk_id"]),
                distance=min(2.0, max(0.0, float(row["distance"]))),
            )
            for row in rows
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    async def _knn(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        k: int,
    ) -> list[Row]:
        """Run a filtered KNN query on the space's index.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            k: How many neighbours.

        Returns:
            The rows (``manifest_id``, ``chunk_id``, ``distance``), nearest first.
        """
        where = (
            f"({version_filter(manifest_ids, tag_filter)})=>[KNN $k @vector $vector AS distance]"
        )
        params = ["PARAMS", 4, "k", k, "vector", vector_bytes(query)]
        shown = ["SORTBY", "distance", "ASC", "RETURN", 3, "manifest_id", "chunk_id", "distance"]
        reply = await self._query(
            "FT.SEARCH", self._index(space.id), where, *params, *shown, "LIMIT", 0, k,
            *self._limits(),
        )  # fmt: skip
        return reply_rows(reply)

    async def _spaces(self) -> list[str]:
        """List this instance's space indexes (``<prefix>:space<id>``).

        Returns:
            Their names.
        """
        found = await self._call(self._open().execute_command("FT._LIST"))
        pattern = re.compile(rf"{re.escape(self.prefix)}:space\d+")
        return [name for name in map(reply_text, reply_items(found)) if pattern.fullmatch(name)]
