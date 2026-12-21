"""What a hybrid search answers: the fused hits or BM25's alone, and who its embedding counts to."""

from collections.abc import Sequence
from dataclasses import replace

from exactdocs.retrieval.constants._modes import RRF_DEPTH
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import (
    AiCaller,
    FallbackReason,
    PipelineAnswer,
    PipelineRequest,
    RetrievalMode,
    SearchHit,
    VectorHit,
    convex_fusion,
    search_terms,
)
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._results import leading_hit


def query_embedding_scopes(request: PipelineRequest) -> tuple[tuple[SpendScope, str], ...]:
    """Name the ledger scopes a search's query embedding counts to.

    An embedding (the embedding budget's scope) made for a search (the instance's, the library's
    and the caller's scopes, as a rerank's), so every budget it may exhaust is checked.

    Args:
        request: The search.

    Returns:
        (kind, ID) of each scope, each once.
    """
    caller = AiCaller(library=request.version.library.casefold(), user=request.caller)
    return tuple(dict.fromkeys([*caller.embedding_scopes(), *caller.scopes()]))


def bm25_answer(
    found: Sequence[SearchHit], limit: int, reason: FallbackReason | None
) -> PipelineAnswer:
    """Answer with the BM25 half alone.

    Args:
        found: BM25's hits, best first (more than ``limit`` tells the answer was cut short).
        limit: How many hits to return at most.
        reason: Why the vectors were not used.

    Returns:
        A ``bm25`` answer.
    """
    return PipelineAnswer(
        mode=RetrievalMode.BM25,
        hits=tuple(found[:limit]),
        candidates=len(found),
        reranked=0,
        complete=len(found) <= limit,
        fallback_reason=reason,
    )


async def fused_answer(
    chunks: ChunkRepository,
    request: PipelineRequest,
    found: Sequence[SearchHit],
    near: Sequence[VectorHit],
    mode: RetrievalMode,
) -> PipelineAnswer:
    """Fuse the top ``RRF_DEPTH`` of both halves and give each kept chunk its snippet.

    Args:
        chunks: Gives the text of chunks only the vectors found, for their snippets.
        request: The search.
        found: The BM25 half, best first; one more than ``RRF_DEPTH`` when it was cut short.
        near: The vector half, nearest first.
        mode: The mode the answer is reported as.

    Returns:
        The fused answer; ``candidates`` counts the chunks of both halves, once each.
    """
    fused = convex_fusion(
        [(h.chunk_id, h.score) for h in found[:RRF_DEPTH]],
        [(h.chunk_id, 1.0 - h.distance) for h in near],
    )
    by_id = {h.chunk_id: h for h in found}
    kept = fused[: request.limit]
    only_vectors = [f.chunk_id for f in kept if f.chunk_id not in by_id]
    stored = (
        await chunks.get_many(request.version.manifest_id, only_vectors) if only_vectors else {}
    )
    terms = search_terms(request.query)
    hits = []
    for rank in kept:
        if (bm25 := by_id.get(rank.chunk_id)) is not None:
            hit = replace(bm25, score=rank.score)
        elif (chunk := stored.get(rank.chunk_id)) is not None:
            hit = leading_hit(rank.chunk_id, rank.score, chunk.chunk.content, terms)
        else:
            continue
        hits.append(replace(hit, bm25_rank=rank.bm25_rank, vector_rank=rank.vector_rank))
    cut = len(found) > RRF_DEPTH or len(near) >= RRF_DEPTH
    return PipelineAnswer(
        mode=mode,
        hits=tuple(hits),
        candidates=len(fused),
        reranked=0,
        complete=not cut and len(fused) <= request.limit,
    )
