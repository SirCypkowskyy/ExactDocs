"""Build the hit of a chunk and group hits by article."""

import re
from collections.abc import Collection, Sequence

from exactdocs.retrieval.constants._modes import VECTOR_SNIPPET_WORDS
from exactdocs.retrieval.models import ChunkId, SearchHit, highlights


def leading_hit(chunk_id: ChunkId, score: float, content: str, terms: Collection[str]) -> SearchHit:
    """Build the hit of a chunk no full-text match marked: its snippet is the start of its text.

    Args:
        chunk_id: The chunk.
        score: Its score in the search.
        content: The chunk's verbatim text.
        terms: The query's terms (``search_terms``), marked where they occur.

    Returns:
        The hit; its snippet is the first ``VECTOR_SNIPPET_WORDS`` words of the text, verbatim
        (a shorter text is its own snippet).
    """
    words = list(re.finditer(r"\S+", content))
    end = words[VECTOR_SNIPPET_WORDS - 1].end() if len(words) > VECTOR_SNIPPET_WORDS else None
    snippet = content[:end].strip()
    return SearchHit(
        chunk_id=chunk_id, score=score, snippet=snippet, highlights=highlights(snippet, terms)
    )


def article_groups(articles: Sequence[str]) -> list[tuple[int, int]]:
    """Group ranked results by article, as ``ResultGrouping.ARTICLE`` orders them.

    The results are the same; only their order changes. An article's group takes the place of
    its best result, and holds its results in their own order (best first).

    Args:
        articles: The article of each result, best result first (a key that names the article,
            with its library when several are searched).

    Returns:
        ``(index of the result, 1-based rank of its group)`` for every result, in the new order.
    """
    rank: dict[str, int] = {}
    for article in articles:
        rank.setdefault(article, len(rank) + 1)
    order = sorted(range(len(articles)), key=lambda i: (rank[articles[i]], i))
    return [(i, rank[articles[i]]) for i in order]
