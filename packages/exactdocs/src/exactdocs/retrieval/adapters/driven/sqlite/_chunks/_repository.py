"""The chunk store: what is written, and the manifests it holds with their counts."""

import json
from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from itertools import batched

from sqlalchemy import bindparam, delete, distinct, exists, func, insert, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.retrieval.adapters.driven.sqlite._chunks._queries import batches
from exactdocs.retrieval.adapters.driven.sqlite._chunks._reads import SqliteChunkReads
from exactdocs.retrieval.adapters.driven.sqlite._chunks._rows import (
    headings_json,
    indexed_manifest,
    iso,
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
    ChunkId,
    ChunkSet,
    ChunkSetKey,
    IndexedManifest,
    ManifestChunk,
    Removed,
    VersionCounts,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteChunkRepository(SqliteChunkReads):
    """Implements ``ports.driven.ChunkRepository`` with SQLAlchemy Core on SQLite."""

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
