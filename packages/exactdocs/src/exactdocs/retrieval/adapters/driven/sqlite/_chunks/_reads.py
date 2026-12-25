"""What ``SqliteChunkRepository`` reads of the chunks themselves."""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._chunks._queries import stored_chunks
from exactdocs.retrieval.adapters.driven.sqlite._chunks._rows import stored_chunk, stored_headings
from exactdocs.retrieval.adapters.driven.sqlite._tables import (
    chunk_set_rows,
    chunks,
    manifest_chunks,
)
from exactdocs.retrieval.constants._indexes import VECTOR_BATCH
from exactdocs.retrieval.models import (
    Chunk,
    ChunkId,
    ChunkKey,
    ChunkSet,
    ChunkSetKey,
    EmbeddingSource,
    SectionRef,
    StoredChunk,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteChunkReads:
    """The chunk sets, chunks and sections the repository reads, each in one query or a few."""

    engine: AsyncEngine
    """The application database."""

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
