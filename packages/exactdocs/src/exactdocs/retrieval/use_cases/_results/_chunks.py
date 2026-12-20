"""Load the chunks of an answer's hits, reusing those read earlier in the search."""

from collections.abc import Mapping

from exactdocs.retrieval.models import ChunkId, PipelineAnswer, SearchableVersion, StoredChunk
from exactdocs.retrieval.ports.driven import ChunkRepository


async def chunks_of(
    chunks: ChunkRepository,
    version: SearchableVersion,
    answer: PipelineAnswer,
    read: Mapping[ChunkId, StoredChunk],
) -> Mapping[ChunkId, StoredChunk]:
    """Load the answer's chunks from the version, reusing those the reranker read already.

    Args:
        chunks: The chunk store.
        version: The version searched: chunks come from its manifest only.
        answer: The hits to show.
        read: Chunks of the same manifest read earlier in this search, by ID.

    Returns:
        The chunks that exist, by ID.
    """
    missing = [h.chunk_id for h in answer.hits if h.chunk_id not in read]
    loaded = await chunks.get_many(version.manifest_id, missing) if missing else {}
    wanted = {h.chunk_id for h in answer.hits}
    return {**{k: v for k, v in read.items() if k in wanted}, **loaded}
