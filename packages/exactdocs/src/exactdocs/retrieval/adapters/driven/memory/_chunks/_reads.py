"""What the in-memory chunk repository answers: chunk sets, chunks, articles, counts."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.retrieval.models import (
    ChunkId,
    ChunkKey,
    ChunkSet,
    ChunkSetKey,
    EmbeddingSource,
    IndexedManifest,
    ManifestChunk,
    SectionRef,
    StoredChunk,
    VersionCounts,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryChunkReads:
    """What ``InMemoryChunkRepository`` holds and answers: chunk sets, chunks and articles."""

    chunk_sets: dict[ChunkSetKey, ChunkSet] = field(default_factory=dict)
    """Stored chunk sets, by (blob SHA, config hash)."""
    manifests: dict[str, IndexedManifest] = field(default_factory=dict)
    """Indexed manifests, by ID."""
    rows: dict[str, dict[ChunkId, ManifestChunk]] = field(default_factory=dict)
    """Each manifest's chunk rows, by chunk ID."""

    async def get_sets(self, keys: Sequence[ChunkSetKey]) -> Mapping[ChunkSetKey, ChunkSet]:
        """Return the stored chunk sets among ``keys``.

        Args:
            keys: The (blob SHA, config hash) keys.

        Returns:
            The stored sets, by key.
        """
        return {key: self.chunk_sets[key] for key in keys if key in self.chunk_sets}

    async def get(self, manifest_id: str, chunk_id: ChunkId) -> StoredChunk | None:
        """Return one chunk of the manifest with its content, or ``None``.

        Args:
            manifest_id: The manifest.
            chunk_id: The chunk.

        Returns:
            The chunk with its row, or ``None`` when the manifest has no such chunk.
        """
        row = self.rows.get(manifest_id, {}).get(chunk_id)
        if row is None:
            return None
        chunk = self.chunk_sets[row.chunk_set].chunks[row.position]
        version_id = self.manifests[manifest_id].version_id
        return StoredChunk(manifest_id=manifest_id, version_id=version_id, row=row, chunk=chunk)

    async def get_many(
        self, manifest_id: str, chunk_ids: Sequence[ChunkId]
    ) -> Mapping[ChunkId, StoredChunk]:
        """Return the chunks of the manifest that exist, by ID; missing IDs are left out.

        Args:
            manifest_id: The manifest.
            chunk_ids: The chunks.

        Returns:
            The chunks found, by ID; missing ones are left out.
        """
        found = {i: await self.get(manifest_id, i) for i in chunk_ids}
        return {i: c for i, c in found.items() if c is not None}

    async def get_across(
        self, wanted: Mapping[str, Collection[ChunkId]]
    ) -> Mapping[tuple[str, ChunkId], StoredChunk]:
        """Return the chunks that exist, by (manifest ID, chunk ID).

        Args:
            wanted: The chunk IDs wanted, by manifest ID.

        Returns:
            The chunks found, by (manifest ID, chunk ID).
        """
        found = {
            (m, i): await self.get(m, i) for m, ids in wanted.items() for i in dict.fromkeys(ids)
        }
        return {key: c for key, c in found.items() if c is not None}

    async def article(self, manifest_id: str, article_path: str) -> Sequence[SectionRef]:
        """Return the sections of one article of the manifest in order, without their text.

        Args:
            manifest_id: The manifest.
            article_path: The article's path.

        Returns:
            The article's sections, in reading order.
        """
        rows = sorted(
            (r for r in self.rows.get(manifest_id, {}).values() if r.article_path == article_path),
            key=lambda r: r.position,
        )
        found: list[SectionRef] = []
        for row in rows:
            chunk = self.chunk_sets[row.chunk_set].chunks[row.position]
            found.append(
                SectionRef(
                    chunk_id=row.chunk_id,
                    position=row.position,
                    heading_path=chunk.heading_path,
                    occurrence_index=chunk.occurrence_index,
                    part=chunk.part,
                    content_hash=chunk.content_hash,
                    anchor=chunk.anchor,
                    headings=chunk.headings,
                )
            )
        return found

    async def counts(self, manifest_id: str) -> VersionCounts:
        """Count the manifest's articles and chunks.

        Args:
            manifest_id: The manifest.

        Returns:
            Its article and chunk counts.
        """
        rows = self.rows.get(manifest_id, {}).values()
        return VersionCounts(articles=len({r.article_path for r in rows}), chunks=len(rows))

    async def counts_many(self, manifest_ids: Collection[str]) -> Mapping[str, VersionCounts]:
        """Count the articles and chunks of each manifest that has chunk rows.

        Args:
            manifest_ids: The manifests.

        Returns:
            The counts per manifest with rows.
        """
        return {i: await self.counts(i) for i in set(manifest_ids) if self.rows.get(i)}

    async def manifests_with_chunk(self, chunk_id: ChunkId) -> Sequence[IndexedManifest]:
        """Return every indexed manifest that has a row for this chunk ID (any status).

        Args:
            chunk_id: The chunk ID.

        Returns:
            The manifests that have a row for it.
        """
        return [self.manifests[i] for i, rows in self.rows.items() if chunk_id in rows]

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
        return [
            m
            for m in self.manifests.values()
            if manifest_id in {None, m.manifest_id}
            and library in {None, m.library}
            and (indexed_before is None or m.indexed_at < indexed_before)
        ]

    async def page(
        self, manifest_id: str, after: ChunkId | None, limit: int
    ) -> Sequence[StoredChunk]:
        """Return the manifest's chunks by chunk ID, a page at a time.

        Args:
            manifest_id: The manifest.
            after: Only chunks whose ID sorts after this one; ``None`` from the first.
            limit: The most chunks returned.

        Returns:
            At most ``limit`` chunks, ordered by chunk ID.
        """
        ids = sorted(i for i in self.rows.get(manifest_id, {}) if after is None or i > after)
        found = [await self.get(manifest_id, i) for i in ids[:limit]]
        return [c for c in found if c is not None]

    async def holding(self, keys: Collection[ChunkKey]) -> Sequence[StoredChunk]:
        """Return every manifest's row of these stored chunks, with the content.

        Args:
            keys: The stored chunks.

        Returns:
            One entry per (manifest, row) holding one of them.
        """
        wanted = set(keys)
        found = [
            await self.get(manifest_id, row.chunk_id)
            for manifest_id, rows in self.rows.items()
            for row in rows.values()
            if (*row.chunk_set, row.position) in wanted
        ]
        return [c for c in found if c is not None]

    async def embedding_sources(
        self, manifest_id: str, keys: Collection[ChunkKey]
    ) -> Mapping[ChunkKey, EmbeddingSource]:
        """Return what each of these chunks of the manifest is embedded from (first path wins).

        Args:
            manifest_id: The manifest.
            keys: The stored chunks.

        Returns:
            The sources found.
        """
        wanted = set(keys)
        found: dict[ChunkKey, EmbeddingSource] = {}
        for row in sorted(self.rows.get(manifest_id, {}).values(), key=lambda r: r.article_path):
            key: ChunkKey = (row.chunk_set[0], row.chunk_set[1], row.position)
            if key in wanted and key not in found:
                chunk = self.chunk_sets[row.chunk_set].chunks[row.position]
                found[key] = EmbeddingSource(
                    article_path=row.article_path,
                    heading_path=chunk.heading_path,
                    content=chunk.content,
                )
        return found
