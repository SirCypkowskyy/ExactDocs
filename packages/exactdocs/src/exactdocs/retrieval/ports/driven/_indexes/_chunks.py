"""The stored chunks: chunk sets shared by content and the rows of each manifest."""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from typing import Protocol

from exactdocs.retrieval.models import (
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


class ChunkRepository(Protocol):
    """Chunk sets (shared by content) and the per-manifest chunk rows that point at them."""

    async def add(
        self,
        manifest: IndexedManifest,
        chunk_sets: Mapping[ChunkSetKey, ChunkSet],
        rows: Sequence[ManifestChunk],
    ) -> int | None:
        """Store the manifest's rows and the chunk sets it needs, in one transaction.

        A chunk set whose key is already stored is left as it is, but its digest must match
        (``ChunkSetMismatchError`` otherwise, nothing is stored). Returns how many chunk sets
        were new, or ``None`` without changing anything when this manifest ID is already indexed.

        Args:
            manifest: The manifest indexed.
            chunk_sets: The chunk sets its rows point at, by key.
            rows: The manifest's chunk rows.

        Returns:
            How many chunk sets were new; ``None`` when the manifest was already indexed.

        Raises:
            ChunkSetMismatchError: A stored set under one of the keys holds other chunks.
        """
        ...

    async def get_sets(self, keys: Sequence[ChunkSetKey]) -> Mapping[ChunkSetKey, ChunkSet]:
        """Return the stored chunk sets among ``keys``, chunks in order; the rest is left out.

        Batched, so a caller may pass thousands of keys.

        Args:
            keys: The (blob SHA, config hash) keys.

        Returns:
            The stored sets, by key.
        """
        ...

    async def get(self, manifest_id: str, chunk_id: ChunkId) -> StoredChunk | None:
        """Return one chunk of the manifest with its content, or ``None``.

        Args:
            manifest_id: The manifest.
            chunk_id: The chunk.

        Returns:
            The chunk with its row, or ``None`` when the manifest has no such chunk.
        """
        ...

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
        ...

    async def get_across(
        self, wanted: Mapping[str, Collection[ChunkId]]
    ) -> Mapping[tuple[str, ChunkId], StoredChunk]:
        """Return the chunks that exist, by (manifest ID, chunk ID), for several manifests at once.

        One query, whatever the number of manifests; missing pairs are left out.

        Args:
            wanted: The chunk IDs wanted, by manifest ID.

        Returns:
            The chunks found, by (manifest ID, chunk ID).
        """
        ...

    async def article(self, manifest_id: str, article_path: str) -> Sequence[SectionRef]:
        """Return the sections of one article of the manifest in order, without their text.

        Empty if the manifest has no such article.

        Args:
            manifest_id: The manifest.
            article_path: The article's path.

        Returns:
            The article's sections, in reading order.
        """
        ...

    async def counts(self, manifest_id: str) -> VersionCounts:
        """Count the manifest's articles and chunks; zeros for an unknown manifest.

        Args:
            manifest_id: The manifest.

        Returns:
            Its article and chunk counts.
        """
        ...

    async def counts_many(self, manifest_ids: Collection[str]) -> Mapping[str, VersionCounts]:
        """Count the articles and chunks of each of these manifests, at once (no query each).

        Args:
            manifest_ids: The manifests.

        Returns:
            The counts per manifest; one without chunk rows (or unknown) is left out.
        """
        ...

    async def manifests_with_chunk(self, chunk_id: ChunkId) -> Sequence[IndexedManifest]:
        """Return every indexed manifest that has a row for this chunk ID (any status).

        Args:
            chunk_id: The chunk ID.

        Returns:
            The manifests that have a row for it.
        """
        ...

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
        ...

    async def remove(self, manifest_ids: Collection[str]) -> Removed:
        """Delete these manifests' rows, then every chunk set no manifest points at.

        Args:
            manifest_ids: The manifests to delete.

        Returns:
            How many manifests and chunk sets were deleted.
        """
        ...

    async def set_tags(self, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> int:
        """Replace the tags copied onto the chunk rows of these article paths of the manifest.

        Chunks and the search index stay as they are. Paths without rows are ignored; returns
        how many rows were changed.

        Args:
            manifest_id: The manifest.
            tags: Each article path's tags now.

        Returns:
            How many rows were changed.
        """
        ...

    async def page(
        self, manifest_id: str, after: ChunkId | None, limit: int
    ) -> Sequence[StoredChunk]:
        """Return the manifest's chunks with their content, by chunk ID, a page at a time.

        What an external index is written (and rebuilt) from.

        Args:
            manifest_id: The manifest; an unknown one has no chunks.
            after: Only chunks whose ID sorts after this one; ``None`` from the first.
            limit: The most chunks returned.

        Returns:
            At most ``limit`` chunks, ordered by chunk ID.
        """
        ...

    async def holding(self, keys: Collection[ChunkKey]) -> Sequence[StoredChunk]:
        """Return every manifest's row of these stored chunks, with the content.

        A chunk shared by several manifests (one blob in several versions) has a row in each.

        Args:
            keys: The stored chunks.

        Returns:
            One entry per (manifest, row) holding one of them, in no particular order.
        """
        ...

    async def embedding_sources(
        self, manifest_id: str, keys: Collection[ChunkKey]
    ) -> Mapping[ChunkKey, EmbeddingSource]:
        """Return what each of these stored chunks is embedded from, as the manifest holds it.

        Args:
            manifest_id: The manifest (it names the article each chunk is in).
            keys: The stored chunks.

        Returns:
            The chunks of the manifest among ``keys``; the others are left out. A blob the
            manifest holds at two paths gives the first path.
        """
        ...
