"""Quoted phrases: only the hits whose chunk holds every one are kept (#695)."""

from dataclasses import replace

from exactdocs.retrieval.models import (
    PipelineAnswer,
    QuotedPhrases,
    RetrievalMode,
    SearchableVersion,
)
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._results import chunks_of


async def holding_phrases(
    chunks: ChunkRepository | None,
    version: SearchableVersion,
    answer: PipelineAnswer,
    phrases: QuotedPhrases,
    depth: int,
) -> PipelineAnswer:
    """Keep the hits that hold every quoted phrase; a ``bm25`` answer holds them already.

    Args:
        chunks: Reads the chunks a mode other than ``bm25`` found; ``None``: none is read.
        version: The version searched: chunks come from its manifest only.
        answer: The pipeline's answer.
        phrases: The query's quoted phrases.
        depth: How many hits the caller takes at most (``ModeChoice.depth``).

    Returns:
        At most ``depth`` hits whose chunk holds every phrase, best first, complete only when
        the answer was and nothing was cut; ``candidates`` counts the hits that hold them and
        ``reranked`` those of the kept ones a native reranker reordered (the first
        ``reranked`` hits of the answer).
    """
    if answer.mode is RetrievalMode.BM25 or chunks is None or not answer.hits:
        return answer.cut(depth)
    stored = await chunks_of(chunks, version, answer, {})
    held = [
        (position, hit)
        for position, hit in enumerate(answer.hits)
        if (chunk := stored.get(hit.chunk_id)) is not None
        and phrases.held_by(chunk.chunk.heading_path, chunk.chunk.content)
    ]
    kept = held[:depth]
    return replace(
        answer,
        hits=tuple(hit for _, hit in kept),
        candidates=len(held),
        reranked=sum(1 for position, _ in kept if position < answer.reranked),
        complete=answer.complete and len(held) <= depth,
    )
