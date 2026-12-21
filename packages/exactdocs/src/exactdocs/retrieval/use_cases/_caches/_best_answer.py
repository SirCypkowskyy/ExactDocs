"""The cached answer a question reuses: the most similar whose picks remain."""

from collections.abc import Awaitable, Callable, Sequence

from exactdocs.retrieval.models import CachedAgentAnswer, CachedPick, CachedQuestion, ChunkId


async def best_answer(
    question: CachedQuestion,
    entries: Sequence[CachedAgentAnswer],
    threshold: float,
    held: Callable[[Sequence[CachedPick]], Awaitable[Sequence[ChunkId]]],
) -> tuple[float, CachedAgentAnswer] | None:
    """Find the most similar answer at or above the threshold whose picks are still there.

    Args:
        question: The search's question.
        entries: The answers that could serve.
        threshold: How similar it must be.
        held: Says which of an answer's picks the pinned version holds under the filter.

    Returns:
        Its similarity and the answer, or ``None``.
    """
    ranked = sorted(
        ((question.similarity(e.question), e) for e in entries),
        key=lambda pair: -pair[0],  # stable: the newest of equally similar ones first
    )
    for score, entry in ranked:
        if score < threshold:
            break
        if await held(entry.picks):
            return score, entry
    return None
