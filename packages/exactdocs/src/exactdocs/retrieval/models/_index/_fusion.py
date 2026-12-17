"""Fusing a BM25 ranking with a vector ranking: reciprocal ranks or a convex combination."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.constants import (
    FUSION_WEIGHT,
    RRF_K,
)
from exactdocs.retrieval.models._index._chunks import ChunkId


@dataclass(frozen=True, slots=True, kw_only=True)
class FusedRank:
    """A chunk's place after fusing two rankings, and its place in each half."""

    chunk_id: ChunkId
    """The chunk."""
    score: float
    """Its fused score (``convex_fusion`` or ``reciprocal_rank_fusion``); higher is better."""
    bm25_rank: int | None
    """Its 1-based rank in the BM25 half, if it is there."""
    vector_rank: int | None
    """Its 1-based rank in the vector half, if it is there."""


def _fused_ranks[K: str | tuple[str, str]](
    bm25: Sequence[K], vectors: Sequence[K], k: int
) -> list[tuple[K, float, int | None, int | None]]:
    """Fuse two rankings with reciprocal rank fusion, whatever names their items.

    Args:
        bm25: The BM25 half, best first.
        vectors: The vector half, nearest first.
        k: The constant damping the weight of the first ranks.

    Returns:
        ``(item, score, bm25 rank, vector rank)`` of every item of either half once, best first:
        ties go to the item BM25 ranks higher, then to the one the vectors rank higher, then to
        the item itself, so the order is reproducible.
    """
    bm25_rank = {c: r for r, c in enumerate(dict.fromkeys(bm25), start=1)}
    vector_rank = {c: r for r, c in enumerate(dict.fromkeys(vectors), start=1)}
    fused = [
        (
            c,
            sum(1 / (k + r) for r in (bm25_rank.get(c), vector_rank.get(c)) if r),
            bm25_rank.get(c),
            vector_rank.get(c),
        )
        for c in dict.fromkeys([*bm25_rank, *vector_rank])
    ]
    unranked = math.inf
    fused.sort(key=lambda f: (-f[1], f[2] or unranked, f[3] or unranked, f[0]))
    return fused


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


def reciprocal_rank_fusion(
    bm25: Sequence[ChunkId], vectors: Sequence[ChunkId], k: int = RRF_K
) -> list[FusedRank]:
    """Fuse two rankings of one version's chunks (RRF, Cormack et al. 2009).

    Only ranks count, never scores, so BM25 scores and cosine distances need no common scale.
    Ties go to the chunk BM25 ranks higher (exact identifiers first), then to the one the vectors
    rank higher, then to the chunk ID, so the order is reproducible.

    Args:
        bm25: The BM25 half, best first.
        vectors: The vector half, nearest first.
        k: The constant damping the weight of the first ranks.

    Returns:
        Every chunk of either half once, best first.
    """
    return [
        FusedRank(chunk_id=c, score=score, bm25_rank=b, vector_rank=v)
        for c, score, b, v in _fused_ranks(bm25, vectors, k)
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestRank:
    """A chunk's place after fusing two rankings of several manifests (across libraries)."""

    manifest_id: str
    """The manifest (so the library version) the chunk was found in."""
    chunk_id: ChunkId
    """The chunk."""
    score: float
    """Its fused score (``convex_fusion`` or ``reciprocal_rank_fusion``); higher is better."""
    bm25_rank: int | None
    """Its 1-based rank in the BM25 half, if it is there."""
    vector_rank: int | None
    """Its 1-based rank in the vector half, if it is there."""


def fuse_across_manifests(
    bm25: Sequence[tuple[str, ChunkId]], vectors: Sequence[tuple[str, ChunkId]], k: int = RRF_K
) -> list[ManifestRank]:
    """Fuse two rankings of chunks of several manifests, as ``reciprocal_rank_fusion`` does.

    A chunk ID can be in several manifests (the same section in two libraries): a chunk is named
    by its manifest and its ID.

    Args:
        bm25: ``(manifest, chunk)`` of the BM25 half, best first.
        vectors: ``(manifest, chunk)`` of the vector half, nearest first.
        k: The constant damping the weight of the first ranks.

    Returns:
        Every chunk of either half once, best first.
    """
    return [
        ManifestRank(manifest_id=m, chunk_id=c, score=score, bm25_rank=b, vector_rank=v)
        for (m, c), score, b, v in _fused_ranks(bm25, vectors, k)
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
