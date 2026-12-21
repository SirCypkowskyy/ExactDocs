"""The agent's picks, held against the pinned version: which remain, why, and the answer."""

from collections.abc import Sequence
from dataclasses import replace

from exactdocs.retrieval.constants._agents import MAX_JUSTIFICATION_CHARS
from exactdocs.retrieval.models import (
    AgentPick,
    CachedPick,
    ChunkId,
    PipelineAnswer,
    PipelineRequest,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
    search_terms,
)
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._agentic import model_text
from exactdocs.retrieval.use_cases._answering import VersionBrowser
from exactdocs.retrieval.use_cases._results import leading_hit


async def held_picks(
    chunks: ChunkRepository,
    version: SearchableVersion,
    tag_filter: TagFilter,
    picks: Sequence[CachedPick],
) -> list[ChunkId]:
    """Say which picks the pinned version holds and the tag filter keeps.

    Args:
        chunks: The version's chunks.
        version: The version searched.
        tag_filter: The search's tag filter.
        picks: A cached answer's picks.

    Returns:
        Their chunk IDs that are still there, in order.
    """
    wanted = list(dict.fromkeys(p.chunk_id for p in picks))
    stored = await chunks.get_many(version.manifest_id, wanted) if wanted else {}
    return [c for c in wanted if c in stored and tag_filter.keeps(stored[c].row.tags)]


async def explained_picks(
    chunks: ChunkRepository,
    request: PipelineRequest,
    browser: VersionBrowser,
    picks: Sequence[AgentPick],
) -> list[CachedPick]:
    """Give each picked chunk its justification and how the agent reached it.

    Args:
        chunks: The version's chunks.
        request: The search.
        browser: The read tools, which recorded the explored path.
        picks: The agent's picks, best first.

    Returns:
        One pick per chunk, in order: its first justification, made safe to show, and the
        calls up to the first that reached its article (every call for a chunk the pinned
        version does not hold, which is dropped later).
    """
    first: dict[ChunkId, str] = {}
    for pick in picks:
        first.setdefault(ChunkId(pick.chunk_id), pick.justification)
    rows = await chunks.get_many(request.version.manifest_id, list(first)) if first else {}
    return [
        CachedPick(
            chunk_id=chunk_id,
            justification=model_text(why, MAX_JUSTIFICATION_CHARS),
            explored_path=browser.path_to(rows[chunk_id].row.article_path)
            if chunk_id in rows
            else (),
        )
        for chunk_id, why in first.items()
    ]


async def picked_answer(
    chunks: ChunkRepository,
    request: PipelineRequest,
    picks: Sequence[CachedPick],
    *,
    candidates: int,
    cache_hit: bool = False,
) -> PipelineAnswer:
    """Keep the picks the pinned version holds and the tag filter allows, as hits.

    Args:
        chunks: The version's chunks.
        request: The search.
        picks: The agent's picks (or a cached answer's), best first, once each.
        candidates: How many chunks the agent looked at.
        cache_hit: The picks come from the agentic answer cache.

    Returns:
        The ``agentic`` answer; each hit carries its justification and explored path.
    """
    wanted = [p.chunk_id for p in picks]
    why = {p.chunk_id: p for p in picks}
    stored = await chunks.get_many(request.version.manifest_id, wanted)
    kept = [
        stored[c] for c in wanted if c in stored and request.tag_filter.keeps(stored[c].row.tags)
    ]
    terms = search_terms(request.query)
    hits = []
    for rank, chunk in enumerate(kept[: request.limit]):
        hit = leading_hit(chunk.row.chunk_id, 1.0 / (rank + 1), chunk.chunk.content, terms)
        pick = why[chunk.row.chunk_id]
        hits.append(
            replace(hit, justification=pick.justification, explored_path=pick.explored_path)
        )
    return PipelineAnswer(
        mode=RetrievalMode.AGENTIC,
        hits=tuple(hits),
        candidates=max(candidates, len(kept)),
        reranked=0,
        complete=len(kept) <= request.limit,
        cache_hit=cache_hit,
    )
