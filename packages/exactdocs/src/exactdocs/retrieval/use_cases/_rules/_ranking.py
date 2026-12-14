"""Order search results: fuse two rankings, rerank, group by article and size the text."""

import math
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace

from exactdocs.retrieval.constants import (
    FUSION_WEIGHT,
    VECTOR_SNIPPET_WORDS,
    WEAK_MATCH_BELOW,
    WHOLE_FIRST_CHUNK_TOKEN_CAP,
)
from exactdocs.retrieval.models import (
    ChunkId,
    Detail,
    FusedRank,
    ManifestRank,
    ModelRole,
    RerankWith,
    SearchHit,
    default_token_budget,
    highlights,
    model_key,
)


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


def _scaled[K](scores: Mapping[K, float]) -> dict[K, float]:
    """Scale scores to 0..1 over their own list (min-max).

    Args:
        scores: The scores by item.

    Returns:
        The scaled scores; all 1 when every score is the same.
    """
    low, high = min(scores.values(), default=0.0), max(scores.values(), default=0.0)
    return {k: (v - low) / (high - low) if high > low else 1.0 for k, v in scores.items()}


def _convex_ranks[K: str | tuple[str, str]](
    bm25: Sequence[tuple[K, float]], vectors: Sequence[tuple[K, float]], weight: float
) -> list[tuple[K, float, int | None, int | None]]:
    """Fuse two scored rankings by a convex combination, whatever names their items.

    Args:
        bm25: The BM25 half with its scores, best first.
        vectors: The vector half with its similarities, nearest first.
        weight: The vector half's weight; BM25's is the rest.

    Returns:
        ``(item, score, bm25 rank, vector rank)`` of every item of either half once, best first,
        ties broken as ``_fused_ranks`` breaks them.
    """
    words = _scaled(dict(reversed(bm25)))  # reversed: an item listed twice keeps its first score
    close = _scaled(dict(reversed(vectors)))
    bm25_rank = {c: r for r, c in enumerate(dict.fromkeys(c for c, _ in bm25), start=1)}
    vector_rank = {c: r for r, c in enumerate(dict.fromkeys(c for c, _ in vectors), start=1)}
    fused = [
        (
            c,
            weight * close.get(c, 0.0) + (1 - weight) * words.get(c, 0.0),
            bm25_rank.get(c),
            vector_rank.get(c),
        )
        for c in dict.fromkeys([*bm25_rank, *vector_rank])
    ]
    unranked = math.inf
    fused.sort(key=lambda f: (-f[1], f[2] or unranked, f[3] or unranked, f[0]))
    return fused


def convex_fusion(
    bm25: Sequence[tuple[ChunkId, float]],
    vectors: Sequence[tuple[ChunkId, float]],
    weight: float = FUSION_WEIGHT,
) -> list[FusedRank]:
    """Fuse two scored rankings of one version's chunks by a convex combination (#745).

    Each half's scores are scaled to 0..1 over that half (min-max), and a chunk scores ``weight``
    times its vector score plus the rest times its BM25 score, 0 for a half it is not in. On the
    golden set's held-out part it put the answer first more often than reciprocal rank fusion.
    Ties go to the chunk BM25 ranks higher, then to the one the vectors rank higher, then to the
    chunk ID, so the order is reproducible.

    Args:
        bm25: The BM25 half with its scores, best first.
        vectors: The vector half with its similarities (higher is nearer), nearest first.
        weight: The vector half's weight.

    Returns:
        Every chunk of either half once, best first.
    """
    return [
        FusedRank(chunk_id=c, score=score, bm25_rank=b, vector_rank=v)
        for c, score, b, v in _convex_ranks(bm25, vectors, weight)
    ]


def convex_fusion_across_manifests(
    bm25: Sequence[tuple[tuple[str, ChunkId], float]],
    vectors: Sequence[tuple[tuple[str, ChunkId], float]],
    weight: float = FUSION_WEIGHT,
) -> list[ManifestRank]:
    """Fuse two scored rankings of chunks of several manifests, as ``convex_fusion`` does.

    Args:
        bm25: ``((manifest, chunk), score)`` of the BM25 half, best first.
        vectors: ``((manifest, chunk), similarity)`` of the vector half, nearest first.
        weight: The vector half's weight.

    Returns:
        Every chunk of either half once, best first.
    """
    return [
        ManifestRank(manifest_id=m, chunk_id=c, score=score, bm25_rank=b, vector_rank=v)
        for (m, c), score, b, v in _convex_ranks(bm25, vectors, weight)
    ]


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


def text_budget(detail: Detail, *, reranked: bool) -> int:
    """The size of ``search_docs``' text when no operator set a budget, in estimated tokens (#748).

    Args:
        detail: How much text the call asked for.
        reranked: Whether a reranker reordered the results.

    Returns:
        ``WHOLE_FIRST_CHUNK_TOKEN_CAP`` for ``detailed``, else ``default_token_budget``.
    """
    return (
        WHOLE_FIRST_CHUNK_TOKEN_CAP
        if detail == "detailed"
        else default_token_budget(reranked=reranked)
    )


def pick_reranker(roles: Collection[ModelRole], wanted: RerankWith) -> RerankWith | None:
    """Decide what reranks a library's searches.

    The judge reranks only when chosen (the library's setting, else the instance's): its role
    defaults to the ``llm`` role, so being configured is not enough to spend an LLM call on every
    search. Chosen but not configured, the cross-encoder reranks when there is one.

    Args:
        roles: The roles configured for the library now.
        wanted: The library's choice, else the instance's.

    Returns:
        The reranker, or ``None`` when nothing reranks.
    """
    if wanted is RerankWith.JUDGE and ModelRole.JUDGE in roles:
        return RerankWith.JUDGE
    if ModelRole.RERANKER in roles:
        return RerankWith.CROSS_ENCODER
    return None


def reorder(hits: Sequence[SearchHit], scores: Sequence[float]) -> tuple[SearchHit, ...]:
    """Order the first hits by the reranker's scores; the rest keep their place after them.

    Args:
        hits: The candidates, best first as the mode found them.
        scores: The reranker's score of each of the first ``len(scores)`` hits, in their order.

    Returns:
        The reranked hits, highest score first (ties keep the mode's order), each carrying its
        reranker score, then the hits that were not reranked, unchanged.
    """
    head = sorted(zip(hits, scores, strict=False), key=lambda pair: -pair[1])
    return (
        *(replace(hit, score=score) for hit, score in head),
        *hits[len(scores) :],
    )


def weak_match(model: str | None, best: float) -> bool | None:
    """Tell whether a reranked search's best score is under its reranker's threshold (#747).

    Args:
        model: The reranker's or the judge's model, as its provider spells it.
        best: The best score it gave, from 0 to 1.

    Returns:
        True when the best match is weak, False when not, ``None`` when the model has no
        measured threshold (``WEAK_MATCH_BELOW``).
    """
    below = WEAK_MATCH_BELOW.get(model_key(model or ""))
    return None if below is None else best < below
