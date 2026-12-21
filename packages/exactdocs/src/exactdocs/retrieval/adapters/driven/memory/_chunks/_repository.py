"""The in-memory chunk repository and its writes."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace

from exactdocs.retrieval.adapters.driven.memory._chunks._reads import InMemoryChunkReads
from exactdocs.retrieval.errors import ChunkSetMismatchError
from exactdocs.retrieval.models import (
    ChunkSet,
    ChunkSetKey,
    IndexedManifest,
    ManifestChunk,
    Removed,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryChunkRepository(InMemoryChunkReads):
    """Implements ``ports.driven.ChunkRepository`` with dictionaries."""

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
        if manifest.manifest_id in self.manifests:
            return None
        for key, value in chunk_sets.items():
            if key in self.chunk_sets and self.chunk_sets[key].digest != value.digest:
                raise ChunkSetMismatchError(*key)
        new = {key: value for key, value in chunk_sets.items() if key not in self.chunk_sets}
        self.chunk_sets.update(new)
        self.manifests[manifest.manifest_id] = manifest
        self.rows[manifest.manifest_id] = {row.chunk_id: row for row in rows}
        return len(new)

    async def remove(self, manifest_ids: Collection[str]) -> Removed:
        """Delete these manifests' rows, then every chunk set no row points at.

        Args:
            manifest_ids: The manifests to delete.

        Returns:
            How many manifests and chunk sets were deleted.
        """
        # O(all rows) per call: a test double, not a place to optimise.
        gone = [i for i in manifest_ids if self.manifests.pop(i, None) is not None]
        for manifest_id in gone:
            del self.rows[manifest_id]
        used = {row.chunk_set for rows in self.rows.values() for row in rows.values()}
        unused = [key for key in self.chunk_sets if key not in used]
        for key in unused:
            del self.chunk_sets[key]
        return Removed(manifests=len(gone), chunk_sets=len(unused))

    async def set_tags(self, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> int:
        """Replace the tags of the named articles' rows of the manifest.

        Args:
            manifest_id: The manifest.
            tags: Each article path's tags now.

        Returns:
            How many rows were changed.
        """
        rows = self.rows.get(manifest_id, {})
        changed = {
            chunk_id: replace(row, tags=tags[row.article_path])
            for chunk_id, row in rows.items()
            if row.article_path in tags and row.tags != tags[row.article_path]
        }
        rows.update(changed)
        return len(changed)
