"""The stored chunk sets of blobs, so ingestion does not chunk them again."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ChunkHeadingOut, ChunkSetsOut, GetChunkSetsQuery, SetChunkOut
from exactdocs.retrieval.ports.driven import ChunkRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class GetChunkSetsUseCase:
    """Implements ``ports.driving.GetChunkSets``."""

    chunks: ChunkRepository
    """Reads the stored chunk sets."""

    async def __call__(self, query: GetChunkSetsQuery) -> ChunkSetsOut:
        """Look the sets up by (blob, config); sets that were never stored are left out.

        Args:
            query: The chunking config and the blobs.

        Returns:
            The stored chunks of each blob that has them.
        """
        found = await self.chunks.get_sets(
            [(sha, query.config_hash) for sha in dict.fromkeys(query.blob_shas)]
        )
        return ChunkSetsOut(
            chunks={
                sha: [
                    SetChunkOut(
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
                            ChunkHeadingOut(
                                heading_path=list(h.heading_path),
                                anchor=h.anchor,
                                starts_chunk=h.starts_chunk,
                            )
                            for h in c.headings
                        ],
                    )
                    for c in chunk_set.chunks
                ]
                for (sha, _), chunk_set in found.items()
            }
        )
