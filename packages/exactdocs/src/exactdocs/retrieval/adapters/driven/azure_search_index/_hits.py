"""Search results as hits, in a fixed order."""

from collections.abc import Sequence

from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.models import BackendHit, ChunkId, NativeRanking


def ranked_hits(rows: Sequence[Document], limit: int) -> list[BackendHit]:
    """Turn search results into hits, best first, ties by chunk ID then manifest ID.

    Args:
        rows: The results (``manifest_id``, ``chunk_id``, ``@search.score``).
        limit: The most hits.

    Returns:
        The hits.
    """
    hits = [
        BackendHit(
            manifest_id=str(row["manifest_id"]),
            chunk_id=ChunkId(str(row["chunk_id"])),
            score=float(row["@search.score"]),
        )
        for row in rows
    ]
    hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
    return hits[:limit]


def reranked_hits(rows: Sequence[Document], limit: int) -> NativeRanking:
    """Turn the results of a semantically reranked query into hits.

    Args:
        rows: The results; those the semantic ranker scored carry ``@search.reranker_score``
            (none of them when it could not rerank: Azure's partial answer).
        limit: The most hits.

    Returns:
        The reranked hits first, by the ranker's score (0 to 4), then the others in the hybrid
        order (Azure reranks the best ``AZURE_SEARCH_SEMANTIC_DEPTH`` only); ties by chunk ID,
        then manifest ID. ``reranked`` counts the ranker's hits kept.
    """
    head = [
        BackendHit(
            manifest_id=str(row["manifest_id"]),
            chunk_id=ChunkId(str(row["chunk_id"])),
            score=float(row["@search.reranker_score"]),
        )
        for row in rows
        if row.get("@search.reranker_score") is not None
    ]
    head.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
    rest = [row for row in rows if row.get("@search.reranker_score") is None]
    hits = [*head, *ranked_hits(rest, len(rest))][:limit]
    return NativeRanking(hits=tuple(hits), reranked=min(len(head), len(hits)))
