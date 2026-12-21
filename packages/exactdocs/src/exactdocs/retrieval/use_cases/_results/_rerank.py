"""Apply a reranker's scores and tell a weak best match."""

from collections.abc import Sequence
from dataclasses import replace

from exactdocs.retrieval.constants._queries import WEAK_MATCH_BELOW
from exactdocs.retrieval.models import SearchHit, model_key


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
