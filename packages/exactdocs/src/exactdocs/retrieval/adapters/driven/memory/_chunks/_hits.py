"""A search hit of the reference search index."""

from exactdocs.retrieval.models import ChunkId, SearchHit, highlights


def hit(chunk_id: ChunkId, score: float, content: str, terms: list[str]) -> SearchHit:
    """Build a hit with a snippet around the first match and its highlights.

    Args:
        chunk_id: The chunk.
        score: Its score.
        content: Its text.
        terms: The query's terms.

    Returns:
        The hit.
    """
    marks = highlights(content, terms)
    start = max(0, marks[0][0] - 40) if marks else 0
    snippet = content[start : start + 160]
    return SearchHit(
        chunk_id=chunk_id, score=score, snippet=snippet, highlights=highlights(snippet, terms)
    )
