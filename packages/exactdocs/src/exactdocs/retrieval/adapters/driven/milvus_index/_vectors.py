"""The vector backend: rows written to a space's collection, and the search."""

from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.milvus_index._queries import (
    cosine_distance,
    listed,
    literal,
    search_filter,
)
from exactdocs.retrieval.adapters.driven.milvus_index._rows import row_key, table_row
from exactdocs.retrieval.adapters.driven.milvus_index._spaces import MilvusSpaces
from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_DELETE_BATCH,
    MILVUS_QUERY_BATCH,
    MILVUS_RETURNED,
    MILVUS_TEXT_FIELD,
    MILVUS_TIE_MARGIN,
    MILVUS_TOP_K,
    MILVUS_UPSERT_BATCH,
    MILVUS_VECTOR_FIELD,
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
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MilvusVectorBackend(MilvusSpaces):
    """Implements ``ports.driven.VectorBackend`` on Milvus (a server, Zilliz Cloud or Lite)."""

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' rows in the space's collection (created when missing).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        del manifest  # every entry names its manifest
        with_vectors = [e for e in entries if e.vector is not None]
        if not with_vectors:
            return
        collection = self._space(space.id)
        fields = await self._ensure(collection, space.spec.dimensions)
        hybrid = MILVUS_TEXT_FIELD in fields
        client = self._open()
        for start in range(0, len(with_vectors), MILVUS_UPSERT_BATCH):
            rows = [
                table_row(e, e.vector or (), hybrid=hybrid)
                for e in with_vectors[start : start + MILVUS_UPSERT_BATCH]
            ]
            await self._call(
                lambda rows=rows: client.upsert(collection, rows, timeout=self.timeout)
            )

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of one version in one space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        collection = self._space(space_id)
        if not chunk_ids or not await self._exists(collection):
            return
        client = self._open()
        keys = [row_key(manifest_id, c) for c in dict.fromkeys(chunk_ids)]
        for start in range(0, len(keys), MILVUS_DELETE_BATCH):
            batch = keys[start : start + MILVUS_DELETE_BATCH]
            await self._call(
                lambda batch=batch: client.delete(collection, ids=batch, timeout=self.timeout)
            )

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every entry of these versions, in every space's collection.

        Args:
            manifest_ids: The versions.
        """
        wanted = list(dict.fromkeys(manifest_ids))
        if not wanted:
            return
        client = self._open()
        for collection in await self._spaces():
            await self._ensure_loaded(collection)
            for start in range(0, len(wanted), MILVUS_DELETE_BATCH):
                where = f"manifest_id in {listed(wanted[start : start + MILVUS_DELETE_BATCH])}"
                await self._call(
                    lambda collection=collection, where=where: client.delete(
                        collection, filter=where, timeout=self.timeout
                    )
                )

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's entries per version (the drift check).

        A server counts them grouped by version in one query; Milvus Lite, which has no grouped
        count (or a server that refuses one), has them read a page at a time.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID; none for an unknown space.
        """
        collection = self._space(space_id)
        if not await self._exists(collection):
            return []
        where = 'manifest_id != ""' if library is None else f"library == {literal(library)}"
        try:
            counted = await self._grouped(collection, where)
        except IndexBackendUnavailableError:  # a server that refuses grouping: count row by row
            counted = None
        if counted is None:
            counted = await self._counted(collection, where)
        return [
            HeldVersion(manifest_id=m, library=lib, entries=n)
            for (m, lib), n in sorted(counted.items())
            if n
        ]

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Return the versions' entries nearest to the query, filtered in Milvus.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        collection = self._space(space.id)
        if not manifest_ids or limit <= 0 or not await self._exists(collection):
            return []
        client = self._open()
        where = search_filter(manifest_ids, tag_filter)
        depth = min(MILVUS_TOP_K, limit + MILVUS_TIE_MARGIN)
        found = await self._call(
            lambda: client.search(
                collection,
                data=[[float(v) for v in query]],
                anns_field=MILVUS_VECTOR_FIELD,
                filter=where,
                limit=depth,
                output_fields=list(MILVUS_RETURNED),
                search_params={"metric_type": "COSINE"},
                timeout=self.timeout,
            )
        )
        wanted = set(manifest_ids)
        hits = [
            BackendNeighbour(
                manifest_id=str(hit["entity"]["manifest_id"]),
                chunk_id=ChunkId(str(hit["entity"]["chunk_id"])),
                distance=cosine_distance(float(hit["distance"])),
            )
            for hit in (found[0] if found else [])
            if hit["entity"]["manifest_id"] in wanted
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    async def _grouped(self, collection: str, where: str) -> Counter[tuple[str, str]] | None:
        """Count the matching rows per version with one grouped query (a server).

        Args:
            collection: The collection.
            where: Which rows.

        Returns:
            The counts by (manifest, library); ``None`` when Milvus did not group them (Milvus
            Lite), or there may be more versions than one query returns.
        """
        client = self._open()
        rows = await self._call(
            lambda: client.query(
                collection,
                filter=where,
                output_fields=["manifest_id", "library", "count(*)"],
                group_by_fields=["manifest_id", "library"],
                limit=MILVUS_TOP_K,
                timeout=self.timeout,
            )
        )
        if len(rows) >= MILVUS_TOP_K or any("manifest_id" not in r for r in rows):
            return None
        return Counter(
            {(str(r["manifest_id"]), str(r["library"])): int(r["count(*)"]) for r in rows}
        )

    async def _counted(self, collection: str, where: str) -> Counter[tuple[str, str]]:
        """Count the matching rows per version by reading them a page at a time.

        Args:
            collection: The collection.
            where: Which rows.

        Returns:
            The counts by (manifest, library).
        """
        client = self._open()

        def count() -> Counter[tuple[str, str]]:
            """Read the rows a page at a time, counting them by version.

            Returns:
                The counts by (manifest, library).
            """
            counted: Counter[tuple[str, str]] = Counter()
            pages = client.query_iterator(
                collection,
                batch_size=MILVUS_QUERY_BATCH,
                filter=where,
                output_fields=["manifest_id", "library"],
                timeout=self.timeout,
            )
            try:
                while page := pages.next():
                    counted.update((str(r["manifest_id"]), str(r["library"])) for r in page)
            finally:
                pages.close()
            return counted

        return await self._call(count)
