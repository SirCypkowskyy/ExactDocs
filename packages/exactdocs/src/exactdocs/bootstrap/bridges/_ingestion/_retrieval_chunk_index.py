"""Ingestion indexes, retags and removes chunks, through retrieval."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exactdocs.ingestion.models import ArticleChunk, ChunkHeading, ImportedVersion
from exactdocs.retrieval.dtos import (
    ArticleChunksIn,
    ArticleTagsIn,
    ChunkHeadingIn,
    ChunkIn,
    DiscardPendingChunksCommand,
    GetChunkSetsQuery,
    IndexManifestCommand,
    RemoveChunksCommand,
    RetagArticlesCommand,
)
from exactdocs.retrieval.ports.driving import (
    DiscardPendingChunks,
    GetChunkSets,
    IndexManifest,
    RemoveChunks,
    RetagArticles,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalChunkIndex:
    """Implements ``ingestion.ports.driven.ChunkIndex`` using retrieval."""

    index_manifest: IndexManifest
    """Retrieval's storing and indexing of a manifest's chunks."""
    get_chunk_sets: GetChunkSets
    """Retrieval's read of the chunks stored for blobs."""
    discard_pending_chunks: DiscardPendingChunks
    """Retrieval's deletion of pending manifests' chunks."""
    remove_chunks: RemoveChunks
    """Retrieval's deletion of removed manifests' chunks."""
    retag_articles: RetagArticles
    """Retrieval's copy of the articles' tags onto their chunks."""

    async def known(
        self, config_hash: str, blob_shas: Sequence[str]
    ) -> Mapping[str, tuple[ArticleChunk, ...]]:
        """Read back the chunks stored for these blobs.

        Args:
            config_hash: The chunking configuration the chunks were made with.
            blob_shas: The blobs.

        Returns:
            Each known blob's chunks, in order.
        """
        found = await self.get_chunk_sets(
            GetChunkSetsQuery(config_hash=config_hash, blob_shas=list(blob_shas))
        )
        return {
            sha: tuple(
                ArticleChunk(
                    heading_path=tuple(c.heading_path),
                    occurrence_index=c.occurrence_index,
                    part=c.part,
                    position=position,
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
                for position, c in enumerate(chunks)
            )
            for sha, chunks in found.chunks.items()
        }

    async def index(self, manifest_id: str, version: ImportedVersion) -> None:
        """Store and index the chunks of the pending manifest.

        Args:
            manifest_id: The pending manifest.
            version: The imported version, with its chunks.
        """
        command = await asyncio.to_thread(self._index_command, manifest_id, version)
        await self.index_manifest(command)

    async def discard(self, *, manifest_id: str | None, library: str) -> None:
        """Delete one pending manifest's chunks, or the library's pending chunks.

        Args:
            manifest_id: The pending manifest, or ``None`` for all of the library's.
            library: The library ID.
        """
        await self.discard_pending_chunks(
            DiscardPendingChunksCommand(
                manifest_id=manifest_id, library=None if manifest_id else library
            )
        )

    async def remove(self, manifest_ids: Sequence[str]) -> None:
        """Delete the chunks of manifests the catalog has just deleted.

        Args:
            manifest_ids: The deleted manifests.
        """
        await self.remove_chunks(RemoveChunksCommand(manifest_ids=list(manifest_ids)))

    async def retag(self, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> None:
        """Copy the articles' tags onto their chunk rows.

        Args:
            manifest_id: The manifest.
            tags: Every tag of each changed article, by path.
        """
        await self.retag_articles(
            RetagArticlesCommand(
                manifest_id=manifest_id,
                articles=[ArticleTagsIn(path=p, tags=list(t)) for p, t in tags.items()],
            )
        )

    @staticmethod
    def _index_command(manifest_id: str, version: ImportedVersion) -> IndexManifestCommand:
        """Build retrieval's command (validates every chunk: off the event loop).

        Args:
            manifest_id: The pending manifest.
            version: The imported version, with its chunks.

        Returns:
            The command.
        """
        return IndexManifestCommand(
            manifest_id=manifest_id,
            library=version.library,
            ref=version.ref,
            config_hash=version.config_hash,
            articles=[
                ArticleChunksIn(
                    path=a.path,
                    blob_sha=a.blob_sha,
                    tags=list(a.tags),
                    chunks=[
                        ChunkIn(
                            heading_path=list(c.heading_path),
                            occurrence_index=c.occurrence_index,
                            part=c.part,
                            content=c.content,
                            content_hash=c.content_hash,
                            anchor=c.anchor,
                            code_languages=list(c.code_languages),
                            headings=None
                            if c.headings is None
                            else [
                                ChunkHeadingIn(
                                    heading_path=list(h.heading_path),
                                    anchor=h.anchor,
                                    starts_chunk=h.starts_chunk,
                                )
                                for h in c.headings
                            ],
                        )
                        for c in a.chunks
                    ],
                )
                for a in version.articles
            ],
        )
