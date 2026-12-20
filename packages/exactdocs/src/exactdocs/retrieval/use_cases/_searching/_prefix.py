"""Keep the hits of articles inside a path prefix, as ``list_articles`` reads it."""

from collections.abc import Mapping
from dataclasses import replace

from exactdocs.retrieval.models import ChunkId, PipelineAnswer, SearchableVersion, StoredChunk
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._results import chunks_of
from exactdocs_kernel import inside


async def inside_prefix(
    chunks: ChunkRepository, version: SearchableVersion, answer: PipelineAnswer, prefix: str
) -> tuple[PipelineAnswer, Mapping[ChunkId, StoredChunk]]:
    """Keep the hits of articles inside ``prefix`` (``path_prefix``, as ``list_articles`` reads it).

    Args:
        chunks: The chunk store.
        version: The version searched: chunks come from its manifest only.
        answer: The ranking, deeper than shown.
        prefix: The directory, cleaned (``clean_path_prefix``).

    Returns:
        The hits inside the directory, best first, still complete only when the ranking was (no
        match was left out of it); and the chunks read, by ID, for the later stages.
    """
    stored = await chunks_of(chunks, version, answer, {})
    kept = tuple(
        hit
        for hit in answer.hits
        if hit.chunk_id in stored and inside(stored[hit.chunk_id].row.article_path, prefix)
    )
    return replace(answer, hits=kept, candidates=len(kept)), stored
