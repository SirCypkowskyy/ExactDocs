"""The vector backend: exact cosine search, and LanceDB's own hybrid search."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from lancedb.rerankers import RRFReranker

from exactdocs.retrieval.adapters.driven.lancedb_index._database import LanceDBStore
from exactdocs.retrieval.adapters.driven.lancedb_index._queries import (
    batches,
    listed,
    quoted,
    search_filter,
    words_match,
)
from exactdocs.retrieval.adapters.driven.lancedb_index._rows import held_in, table_rows
from exactdocs.retrieval.constants._embedded import LANCEDB_TIE_MARGIN
from exactdocs.retrieval.constants._modes import RRF_DEPTH, RRF_K
from exactdocs.retrieval.models import (
    BackendHit,
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
    as_float32,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LanceDBVectorBackend:
    """Implements ``ports.driven.VectorBackend`` and ``NativeHybrid`` with LanceDB.

    ``nearest`` is an exact cosine search over the asked versions' rows; ``hybrid`` adds
    LanceDB's full-text search on the same rows and fuses both with its RRF reranker.
    """

    store: LanceDBStore
    """The database."""

    @property
    def name(self) -> str:
        """The registered name."""
        return self.store.name

    async def open(self) -> None:
        """Connect and check the database answers."""
        await self.store.open()

    async def close(self) -> None:
        """Index what is pending and release the connection."""
        await self.store.close()

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries in the space's table (made on its first write).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        rows = [
            e for e in entries if e.vector is not None and e.manifest_id == manifest.manifest_id
        ]
        if not rows:
            return
        name = self.store.settings.space_table(space.id)
        dimensions = space.spec.dimensions
        async with self.store.writing():
            with self.store.guard():
                table = await self.store.made(name, dimensions)
                await (
                    table.merge_insert(["manifest_id", "chunk_id"])
                    .when_matched_update_all()
                    .when_not_matched_insert_all()
                    .execute(table_rows(rows, dimensions))
                )
            await self.store.wrote(name, len(rows))

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks; unknown ones are ignored.
        """
        if not chunk_ids:
            return
        name = self.store.settings.space_table(space_id)
        async with self.store.writing():
            with self.store.guard():
                table = await self.store.table(name)
                if table is None:
                    return
                for batch in batches(chunk_ids):
                    await table.delete(
                        f"manifest_id = {quoted(manifest_id)} AND chunk_id IN ({listed(batch)})"
                    )
            await self.store.wrote(name, 1)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries in every space.

        Args:
            manifest_ids: The versions; unknown ones are ignored.
        """
        async with self.store.writing():
            with self.store.guard():
                names = await self.store.tables(self.store.settings.space_tables)
                for name in names:
                    table = await self.store.table(name)
                    if table is None:
                        continue
                    for batch in batches(manifest_ids):
                        await table.delete(f"manifest_id IN ({listed(batch)})")
            for name in names:
                await self.store.wrote(name, 1)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop a space's table; a no-op for an unknown space.

        Args:
            space_id: The space.
        """
        name = self.store.settings.space_table(space_id)
        async with self.store.writing():
            with self.store.guard():
                await self.store.drop(name)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space holds.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held; empty for an unknown space.
        """
        with self.store.guard():
            return await held_in(self.store, self.store.settings.space_table(space_id), library)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Compare the query with every vector of the versions (exact cosine distance).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit <= 0:
            return []
        with self.store.guard():
            table = await self.store.table(self.store.settings.space_table(space.id))
            if table is None:
                return []
            rows = await (
                table.query()
                .nearest_to(list(as_float32(query)))
                .distance_type("cosine")
                .where(search_filter(manifest_ids, tag_filter))
                .select(["manifest_id", "chunk_id", "_distance"])
                .limit(limit + LANCEDB_TIE_MARGIN)
                .to_list()
            )
        hits = [
            BackendNeighbour(
                manifest_id=row["manifest_id"],
                chunk_id=ChunkId(row["chunk_id"]),
                distance=max(0.0, float(row["_distance"])),
            )
            for row in rows
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries by LanceDB's full-text and vector searches together.

        Each half takes the best ``RRF_DEPTH`` (or ``limit``) rows of the versions, filtered
        before ranking and ordered with ties by chunk ID: LanceDB's full-text search (BM25) and
        its exact cosine search. LanceDB's reciprocal rank fusion reranker (``k`` = ``RRF_K``)
        fuses them. A query without terms ranks by the vector alone.

        Args:
            space: The space the vector belongs to.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector, from the space's model.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The fused hits, best first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit <= 0:
            return []
        if not query.terms:
            near = await self.nearest(space, manifest_ids, vector, tag_filter, limit)
            return [
                BackendHit(manifest_id=h.manifest_id, chunk_id=h.chunk_id, score=1 / (RRF_K + n))
                for n, h in enumerate(near, start=1)
            ]
        depth = max(RRF_DEPTH, limit)
        where = search_filter(manifest_ids, tag_filter)
        with self.store.guard():
            table = await self.store.table(self.store.settings.space_table(space.id))
            if table is None:
                return []
            near = await (
                table.query()
                .nearest_to(list(as_float32(vector)))
                .distance_type("cosine")
                .where(where)
                .select(["manifest_id", "chunk_id", "_distance"])
                .with_row_id()
                .limit(depth)
                .to_arrow()
            )
            words = await (
                table.query()
                .nearest_to_text(words_match(query))
                .where(where)
                .select(["manifest_id", "chunk_id", "_score"])
                .with_row_id()
                .limit(depth)
                .to_arrow()
            )
            fused = RRFReranker(K=RRF_K).rerank_hybrid(
                query.text,
                near.sort_by([("_distance", "ascending"), ("chunk_id", "ascending")]),
                words.sort_by([("_score", "descending"), ("chunk_id", "ascending")]),
            )
        hits = [
            BackendHit(
                manifest_id=row["manifest_id"],
                chunk_id=ChunkId(row["chunk_id"]),
                score=float(row["_relevance_score"]),
            )
            for row in fused.to_pylist()
        ]
        hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
        return hits[:limit]
