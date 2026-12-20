"""Store the chunks of a manifest ingestion made, and make them searchable."""

import asyncio
from dataclasses import dataclass

from exactdocs.retrieval.dtos import IndexedManifestOut, IndexManifestCommand
from exactdocs.retrieval.models import (
    Chunk,
    ChunkHeading,
    ChunkSet,
    ChunkSetKey,
    IndexedManifest,
    ManifestChunk,
)
from exactdocs.retrieval.ports.driven import ChunkRepository, SearchIndex
from exactdocs.retrieval.use_cases._external import ExternalIndexes
from exactdocs.retrieval.use_cases._index_rows import article_chunk_rows
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexManifestUseCase:
    """Implements ``ports.driving.IndexManifest``."""

    chunks: ChunkRepository
    """Stores the rows and chunk sets."""
    search: SearchIndex
    """Indexes the new chunk sets."""
    clock: Clock
    """Stamps the manifest's indexing time."""
    external: ExternalIndexes | None = None
    """Writes the version to the external backends; ``None``: every index is the database's."""

    async def __call__(self, command: IndexManifestCommand) -> IndexedManifestOut:
        """Compute the chunk IDs, store the rows plus the new chunk sets, and make them searchable.

        Call it between the catalog's store (pending) and its activate, never after. With
        external backends the version is written to them too (also when it was already indexed:
        a replay fills what a crash left out); a backend that does not take it fails the import,
        so the version is never published without its external copy.

        Args:
            command: The manifest and its articles' chunks.

        Returns:
            The chunk IDs by article and how many chunk sets were new.
        """
        library = command.library.lower()
        manifest = IndexedManifest(
            manifest_id=command.manifest_id,
            version_id=f"{library}/{command.ref}",
            library=library,
            indexed_at=self.clock.now(),
        )
        chunk_sets, rows = await asyncio.to_thread(self._build, command, manifest)
        stored = await self.chunks.add(manifest, chunk_sets, rows)
        # Also when the manifest was already indexed: a crash between the two calls above and
        # below leaves sets without index entries, and indexing only fills gaps.
        for chunk_set in chunk_sets.values():
            await self.search.index(chunk_set)
        if self.external is not None:
            await self.external.put_version(manifest)
        ids: dict[str, list[str]] = {a.path: [] for a in command.articles}
        for row in rows:
            ids[row.article_path].append(row.chunk_id)
        return IndexedManifestOut(
            manifest_id=command.manifest_id,
            chunk_ids=ids,
            chunk_sets_stored=stored or 0,
            already_indexed=stored is None,
        )

    @staticmethod
    def _build(
        command: IndexManifestCommand, manifest: IndexedManifest
    ) -> tuple[dict[ChunkSetKey, ChunkSet], list[ManifestChunk]]:
        """Make the chunk sets and rows: CPU-bound (chunk IDs are hashed), so run in a thread.

        Args:
            command: The manifest and its articles' chunks.
            manifest: The manifest being indexed.

        Returns:
            The chunk sets by key, and the manifest's rows.
        """
        chunk_sets: dict[ChunkSetKey, ChunkSet] = {}
        rows: list[ManifestChunk] = []
        for article in command.articles:
            chunk_set = chunk_sets.setdefault(
                (article.blob_sha, command.config_hash),
                ChunkSet(
                    blob_sha=article.blob_sha,
                    config_hash=command.config_hash,
                    chunks=tuple(
                        Chunk(
                            heading_path=tuple(c.heading_path),
                            occurrence_index=c.occurrence_index,
                            part=c.part,
                            content=c.content,
                            content_hash=c.content_hash,
                            anchor=c.anchor,
                            code_languages=tuple(c.code_languages),
                            headings=None
                            if c.headings is None
                            else tuple(
                                ChunkHeading(
                                    heading_path=tuple(h.heading_path),
                                    anchor=h.anchor,
                                    starts_chunk=h.starts_chunk,
                                )
                                for h in c.headings
                            ),
                        )
                        for c in article.chunks
                    ),
                ),
            )
            rows += article_chunk_rows(
                manifest.version_id, article.path, chunk_set, tuple(article.tags)
            )
        return chunk_sets, rows
