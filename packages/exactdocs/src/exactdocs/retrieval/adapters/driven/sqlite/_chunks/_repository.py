"""The chunk store: chunk sets, manifests and the rows between them."""

import json
from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from itertools import batched

from sqlalchemy import bindparam, delete, distinct, exists, func, insert, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._chunks._queries import batches, stored_chunks
from exactdocs.retrieval.adapters.driven.sqlite._chunks._rows import (
    headings_json,
    indexed_manifest,
    iso,
    stored_chunk,
    stored_headings,
)
from exactdocs.retrieval.adapters.driven.sqlite._tables import (
    chunk_set_rows,
    chunks,
    indexed_manifests,
    manifest_chunks,
)
from exactdocs.retrieval.constants._indexes import VECTOR_BATCH
from exactdocs.retrieval.errors import ChunkSetMismatchError
from exactdocs.retrieval.models import (
    Chunk,
    ChunkId,
    ChunkKey,
    ChunkSet,
    ChunkSetKey,
    EmbeddingSource,
    IndexedManifest,
    ManifestChunk,
    Removed,
    SectionRef,
    StoredChunk,
    VersionCounts,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteChunkRepository:
    """Implements ``ports.driven.ChunkRepository`` with SQLAlchemy Core on SQLite."""

    engine: AsyncEngine
    """The application database."""

    def _write(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """Begin a write transaction with BEGIN IMMEDIATE (see the catalog's manifest repository).

        Returns:
            The transaction's connection, as a context manager.
        """
        return self.engine.execution_options(begin_immediate=True).begin()

    async def add(
        self,
        manifest: IndexedManifest,
        chunk_sets: Mapping[ChunkSetKey, ChunkSet],
        rows: Sequence[ManifestChunk],
    ) -> int | None:
        """Store rows and the new chunk sets; ``None`` when the manifest is already indexed.

        Args:
            manifest: The manifest indexed.
            chunk_sets: The chunk sets its rows point at, by key.
            rows: The manifest's chunk rows.

        Returns:
            How many chunk sets were new; ``None`` when the manifest was already indexed.

        Raises:
            ChunkSetMismatchError: A stored set under one of the keys holds other chunks.
        """
        async with self._write() as connection:
            if await connection.scalar(
                select(exists().where(indexed_manifests.c.manifest_id == manifest.manifest_id))
            ):
                return None
            # Look up only this manifest's keys (batched), never the whole table.
            known: dict[ChunkSetKey, str] = {}
            keys = list(chunk_sets)
            for start in range(0, len(keys), 400):  # two bound variables per key
                found = await connection.execute(
                    select(chunk_set_rows).where(
                        tuple_(chunk_set_rows.c.blob_sha, chunk_set_rows.c.config_hash).in_(
                            keys[start : start + 400]
                        )
                    )
                )
                known |= {(r.blob_sha, r.config_hash): r.digest for r in found}
            for key, digest in known.items():
                if chunk_sets[key].digest != digest:
                    raise ChunkSetMismatchError(*key)
            new = [s for key, s in chunk_sets.items() if key not in known]
            if new:
                await connection.execute(
                    insert(chunk_set_rows),
                    [
                        {"blob_sha": s.blob_sha, "config_hash": s.config_hash, "digest": s.digest}
                        for s in new
                    ],
                )
            chunk_rows = [
                {
                    "blob_sha": s.blob_sha,
                    "config_hash": s.config_hash,
                    "position": i,
                    "heading_path": json.dumps(c.heading_path),
                    "occurrence_index": c.occurrence_index,
                    "part": c.part,
                    "content": c.content,
                    "content_hash": c.content_hash,
                    "anchor": c.anchor,
                    "code_languages": json.dumps(c.code_languages),
                    "headings": headings_json(c.headings),
                }
                for s in new
                for i, c in enumerate(s.chunks)
            ]
            if chunk_rows:
                await connection.execute(insert(chunks), chunk_rows)
            await connection.execute(
                insert(indexed_manifests).values(
                    manifest_id=manifest.manifest_id,
                    version_id=manifest.version_id,
                    library=manifest.library,
                    indexed_at=iso(manifest.indexed_at),
                )
            )
            if rows:
                await connection.execute(
                    insert(manifest_chunks),
                    [
                        {
                            "manifest_id": manifest.manifest_id,
                            "chunk_id": r.chunk_id,
                            "article_path": r.article_path,
                            "position": r.position,
                            "total": r.total,
                            "prev_chunk_id": r.prev_chunk_id,
                            "next_chunk_id": r.next_chunk_id,
                            "tags": json.dumps(r.tags),
                            "blob_sha": r.chunk_set[0],
                            "config_hash": r.chunk_set[1],
                        }
                        for r in rows
                    ],
                )
            return len(new)

    async def get_sets(self, keys: Sequence[ChunkSetKey]) -> Mapping[ChunkSetKey, ChunkSet]:
        """Return the stored chunk sets among ``keys``, with their chunks in order.

        Args:
            keys: The (blob SHA, config hash) keys.

        Returns:
            The stored sets, by key.
        """
        found: dict[ChunkSetKey, list[Chunk]] = {}
        async with self.engine.connect() as connection:
            for start in range(0, len(keys), 400):  # two bound variables per key
                batch = list(keys[start : start + 400])
                on = tuple_(chunk_set_rows.c.blob_sha, chunk_set_rows.c.config_hash).in_(batch)
                for row in await connection.execute(select(chunk_set_rows).where(on)):
                    found[row.blob_sha, row.config_hash] = []
                rows = await connection.execute(
                    select(chunks)
                    .where(tuple_(chunks.c.blob_sha, chunks.c.config_hash).in_(batch))
                    .order_by(chunks.c.blob_sha, chunks.c.config_hash, chunks.c.position)
                )
                for row in rows:
                    found[row.blob_sha, row.config_hash].append(
                        Chunk(
                            heading_path=tuple(json.loads(row.heading_path)),
                            occurrence_index=row.occurrence_index,
                            part=row.part,
                            content=row.content,
                            content_hash=row.content_hash,
                            anchor=row.anchor,
                            code_languages=tuple(json.loads(row.code_languages)),
                            headings=stored_headings(row.headings),
                        )
                    )
        return {
            key: ChunkSet(blob_sha=key[0], config_hash=key[1], chunks=tuple(cs))
            for key, cs in found.items()
        }

    async def get(self, manifest_id: str, chunk_id: ChunkId) -> StoredChunk | None:
        """Return one chunk of the manifest with its content, or ``None``.

        Args:
            manifest_id: The manifest.
            chunk_id: The chunk.

        Returns:
            The chunk with its row, or ``None`` when the manifest has no such chunk.
        """
        return (await self.get_many(manifest_id, [chunk_id])).get(chunk_id)

    async def get_many(
        self, manifest_id: str, chunk_ids: Sequence[ChunkId]
    ) -> Mapping[ChunkId, StoredChunk]:
        """Return the chunks of the manifest that exist, by ID, in one query.

        Args:
            manifest_id: The manifest.
            chunk_ids: The chunks.

        Returns:
            The chunks found, by ID; missing ones are left out.
        """
        if not chunk_ids:
            return {}
        query = stored_chunks().where(
            manifest_chunks.c.manifest_id == manifest_id,
            manifest_chunks.c.chunk_id.in_(list(chunk_ids)),
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return {ChunkId(row.chunk_id): stored_chunk(manifest_id, row) for row in rows}

    async def get_across(
        self, wanted: Mapping[str, Collection[ChunkId]]
    ) -> Mapping[tuple[str, ChunkId], StoredChunk]:
        """Return the chunks that exist, by (manifest ID, chunk ID), in one query.

        Args:
            wanted: The chunk IDs wanted, by manifest ID.

        Returns:
            The chunks found, by (manifest ID, chunk ID).
        """
        if not wanted:
            return {}
        # Chunk IDs hash their version, so the cross product of the two lists holds little more
        # than the wanted pairs (at most 51 manifests x 51 IDs: a page of results); the rest is
        # dropped below.
        every_id = list({i for ids in wanted.values() for i in ids})
        query = (
            stored_chunks()
            .where(manifest_chunks.c.manifest_id.in_(list(wanted)))
            .where(manifest_chunks.c.chunk_id.in_(every_id))
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return {
            (row.manifest_id, ChunkId(row.chunk_id)): stored_chunk(row.manifest_id, row)
            for row in rows
            if row.chunk_id in wanted[row.manifest_id]
        }

    async def article(self, manifest_id: str, article_path: str) -> Sequence[SectionRef]:
        """Return the sections of one article in order: one indexed query, no chunk text.

        Args:
            manifest_id: The manifest.
            article_path: The article's path.

        Returns:
            The article's sections, in reading order.
        """
        query = (
            stored_chunks()
            .with_only_columns(
                manifest_chunks.c.chunk_id,
                manifest_chunks.c.position,
                chunks.c.heading_path,
                chunks.c.occurrence_index,
                chunks.c.part,
                chunks.c.content_hash,
                chunks.c.anchor,
                chunks.c.headings,
            )
            .where(
                manifest_chunks.c.manifest_id == manifest_id,
                manifest_chunks.c.article_path == article_path,
            )
            .order_by(manifest_chunks.c.position)
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return [
            SectionRef(
                chunk_id=ChunkId(r.chunk_id),
                position=r.position,
                heading_path=tuple(json.loads(r.heading_path)),
                occurrence_index=r.occurrence_index,
                part=r.part,
                content_hash=r.content_hash,
                anchor=r.anchor,
                headings=stored_headings(r.headings),
            )
            for r in rows
        ]

    async def counts(self, manifest_id: str) -> VersionCounts:
        """Count the manifest's articles and chunks.

        Args:
            manifest_id: The manifest.

        Returns:
            Its article and chunk counts.
        """
        query = select(func.count(distinct(manifest_chunks.c.article_path)), func.count()).where(
            manifest_chunks.c.manifest_id == manifest_id
        )
        async with self.engine.connect() as connection:
            articles, chunk_count = (await connection.execute(query)).one()
        return VersionCounts(articles=articles, chunks=chunk_count)

    async def counts_many(self, manifest_ids: Collection[str]) -> Mapping[str, VersionCounts]:
        """Count each manifest's articles and chunks: one grouped query per batch of IDs.

        Args:
            manifest_ids: The manifests.

        Returns:
            The counts per manifest with chunk rows.
        """
        found: dict[str, VersionCounts] = {}
        rows = manifest_chunks.c
        async with self.engine.connect() as connection:
            for part in batched(sorted(set(manifest_ids)), VECTOR_BATCH, strict=False):
                result = await connection.execute(
                    select(rows.manifest_id, func.count(distinct(rows.article_path)), func.count())
                    .where(rows.manifest_id.in_(part))
                    .group_by(rows.manifest_id)
                )
                found |= {
                    manifest: VersionCounts(articles=articles, chunks=chunk_count)
                    for manifest, articles, chunk_count in result
                }
        return found

    async def manifests_with_chunk(self, chunk_id: ChunkId) -> Sequence[IndexedManifest]:
        """Return every indexed manifest that has a row for this chunk ID (any status).

        Args:
            chunk_id: The chunk ID.

        Returns:
            The manifests that have a row for it.
        """
        query = (
            select(indexed_manifests)
            .join(manifest_chunks, manifest_chunks.c.manifest_id == indexed_manifests.c.manifest_id)
            .where(manifest_chunks.c.chunk_id == chunk_id)
        )
        async with self.engine.connect() as connection:
            found = (await connection.execute(query)).all()
        return tuple(indexed_manifest(r) for r in found)

    async def find_manifests(
        self, *, manifest_id: str | None, library: str | None, indexed_before: datetime | None
    ) -> Sequence[IndexedManifest]:
        """Return the indexed manifests that match every given filter.

        Args:
            manifest_id: Only this manifest, if given.
            library: Only manifests of this library (lower case), if given.
            indexed_before: Only manifests indexed before this time, if given.

        Returns:
            The matching manifests.
        """
        query = select(indexed_manifests)
        if manifest_id is not None:
            query = query.where(indexed_manifests.c.manifest_id == manifest_id)
        if library is not None:
            query = query.where(indexed_manifests.c.library == library)
        if indexed_before is not None:
            query = query.where(indexed_manifests.c.indexed_at < iso(indexed_before))
        async with self.engine.connect() as connection:
            found = (await connection.execute(query)).all()
        return tuple(indexed_manifest(r) for r in found)

    async def remove(self, manifest_ids: Collection[str]) -> Removed:
        """Delete these manifests' rows, then every chunk set no row points at.

        Args:
            manifest_ids: The manifests to delete.

        Returns:
            How many manifests and chunk sets were deleted.
        """
        async with self._write() as connection:
            gone = 0
            for batch in batches(list(manifest_ids)):
                gone += (
                    await connection.execute(
                        delete(indexed_manifests).where(indexed_manifests.c.manifest_id.in_(batch))
                    )
                ).rowcount
            # Sets with no chunk rows (articles without sections) are never referenced, so they
            # go here too and count in `chunk_sets`.
            unused = await connection.execute(
                delete(chunk_set_rows).where(
                    ~exists().where(
                        manifest_chunks.c.blob_sha == chunk_set_rows.c.blob_sha,
                        manifest_chunks.c.config_hash == chunk_set_rows.c.config_hash,
                    )
                )
            )
        return Removed(manifests=gone, chunk_sets=unused.rowcount)

    async def set_tags(self, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> int:
        """One UPDATE per article: its rows are found by the (manifest, path) index.

        Args:
            manifest_id: The manifest.
            tags: Each article path's tags now.

        Returns:
            How many rows were changed.
        """
        if not tags:
            return 0
        statement = (
            update(manifest_chunks)
            .where(
                manifest_chunks.c.manifest_id == bindparam("manifest"),
                manifest_chunks.c.article_path == bindparam("path"),
                manifest_chunks.c.tags != bindparam("new_tags"),
            )
            .values(tags=bindparam("new_tags"))
        )
        async with self._write() as connection:
            changed = 0
            for path, article_tags in tags.items():
                result = await connection.execute(
                    statement,
                    {"manifest": manifest_id, "path": path, "new_tags": json.dumps(article_tags)},
                )
                changed += result.rowcount
        return changed

    async def page(
        self, manifest_id: str, after: ChunkId | None, limit: int
    ) -> Sequence[StoredChunk]:
        """Return the manifest's chunks by chunk ID, a page at a time (its primary key's order).

        Args:
            manifest_id: The manifest.
            after: Only chunks whose ID sorts after this one; ``None`` from the first.
            limit: The most chunks returned.

        Returns:
            At most ``limit`` chunks, ordered by chunk ID.
        """
        query = stored_chunks().where(manifest_chunks.c.manifest_id == manifest_id)
        if after is not None:
            query = query.where(manifest_chunks.c.chunk_id > after)
        query = query.order_by(manifest_chunks.c.chunk_id).limit(limit)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return [stored_chunk(manifest_id, row) for row in rows]

    async def holding(self, keys: Collection[ChunkKey]) -> Sequence[StoredChunk]:
        """Return every manifest's row of these stored chunks, by the chunk set index.

        Args:
            keys: The stored chunks.

        Returns:
            One entry per (manifest, row) holding one of them.
        """
        columns = tuple_(
            manifest_chunks.c.blob_sha, manifest_chunks.c.config_hash, manifest_chunks.c.position
        )
        found: list[StoredChunk] = []
        async with self.engine.connect() as connection:
            # three bound variables per key
            for batch in batched(sorted(set(keys)), VECTOR_BATCH, strict=False):
                rows = await connection.execute(stored_chunks().where(columns.in_(batch)))
                found += [stored_chunk(row.manifest_id, row) for row in rows]
        return found

    async def embedding_sources(
        self, manifest_id: str, keys: Collection[ChunkKey]
    ) -> Mapping[ChunkKey, EmbeddingSource]:
        """Read the heading path and text of these chunks, with the manifest's first path of each.

        Args:
            manifest_id: The manifest.
            keys: The stored chunks.

        Returns:
            The sources found.
        """
        columns = tuple_(
            manifest_chunks.c.blob_sha, manifest_chunks.c.config_hash, manifest_chunks.c.position
        )
        found: dict[ChunkKey, EmbeddingSource] = {}
        async with self.engine.connect() as connection:
            for batch in batched(
                sorted(keys), VECTOR_BATCH, strict=False
            ):  # three bound variables per key
                rows = await connection.execute(
                    select(
                        manifest_chunks.c.article_path,
                        chunks.c.blob_sha,
                        chunks.c.config_hash,
                        chunks.c.position,
                        chunks.c.heading_path,
                        chunks.c.content,
                    )
                    .select_from(
                        manifest_chunks.join(
                            chunks,
                            (chunks.c.blob_sha == manifest_chunks.c.blob_sha)
                            & (chunks.c.config_hash == manifest_chunks.c.config_hash)
                            & (chunks.c.position == manifest_chunks.c.position),
                        )
                    )
                    .where(manifest_chunks.c.manifest_id == manifest_id, columns.in_(batch))
                    .order_by(manifest_chunks.c.article_path)
                )
                for row in rows:
                    key: ChunkKey = (row.blob_sha, row.config_hash, row.position)
                    if key not in found:
                        found[key] = EmbeddingSource(
                            article_path=row.article_path,
                            heading_path=tuple(json.loads(row.heading_path)),
                            content=row.content,
                        )
        return found
