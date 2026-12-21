"""How a search orders its results, and how whole chunks fill an answer's budget (#734, #748)."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Literal

from exactdocs.retrieval.constants._queries import (
    CHARS_PER_TOKEN,
    DEFAULT_QUERY_DOCS_TOKEN_BUDGET,
    RERANKED_QUERY_DOCS_TOKEN_BUDGET,
    WHOLE_FIRST_CHUNK_TOKEN_CAP,
)


class ResultGrouping(StrEnum):
    """How a search orders the results it returns."""

    ARTICLE = "article"
    """One group per article, the groups ordered by their best result and each group's results
    best first: the article that answers best comes first with everything of it that matched."""
    CHUNK = "chunk"
    """Each result on its own, best first."""


type Detail = Literal["concise", "detailed"]
"""How much text a ``search_docs`` call asks for: ``concise`` (the default budget) or ``detailed``
(up to ``WHOLE_FIRST_CHUNK_TOKEN_CAP``)."""


def default_token_budget(*, reranked: bool) -> int:
    """The size of an answer of whole chunks when no operator set one, in estimated tokens (#734).

    Args:
        reranked: Whether a reranker reordered the chunks.

    Returns:
        ``RERANKED_QUERY_DOCS_TOKEN_BUDGET`` after a reranker, else
        ``DEFAULT_QUERY_DOCS_TOKEN_BUDGET``.
    """
    return RERANKED_QUERY_DOCS_TOKEN_BUDGET if reranked else DEFAULT_QUERY_DOCS_TOKEN_BUDGET


class Packed(StrEnum):
    """What becomes of one chunk packed into an answer's budget."""

    WHOLE = "whole"
    """It comes whole."""
    POINTER = "pointer"
    """It could never fit, so it is named without its text."""
    LEFT_OUT = "left_out"
    """It would fit, but the room was used up before it."""


def pack(
    sizes: Sequence[tuple[int, int]], budget: int, *, overhead: int = 0, whole_first: bool
) -> list[Packed]:
    """Decide which chunks of an answer come whole, best first, within its budget (#734, #748).

    A chunk is never cut. One that finds the room used up is left out, and a smaller one after it
    may still fit; one too big for the budget is a pointer while the pointer fits. With
    ``whole_first`` (a default budget) the best chunk comes whole even past the budget, while the
    whole answer stays within ``WHOLE_FIRST_CHUNK_TOKEN_CAP``; without it (an operator's budget)
    the budget is a hard cap.

    Args:
        sizes: Each chunk's characters whole and as a pointer, best first.
        budget: The characters of the whole answer.
        overhead: Its characters besides the chunks.
        whole_first: Whether the best chunk may come whole past the budget.

    Returns:
        What becomes of each chunk, in order.
    """
    room = budget - overhead
    first_room = WHOLE_FIRST_CHUNK_TOKEN_CAP * CHARS_PER_TOKEN - overhead if whole_first else room
    used, packed = 0, []
    for i, (whole, pointer) in enumerate(sizes):
        if used + whole <= room or (i == 0 and whole <= first_room):
            packed.append(Packed.WHOLE)
            used += whole
        elif whole > room and used + pointer <= room:
            packed.append(Packed.POINTER)
            used += pointer
        else:
            packed.append(Packed.LEFT_OUT)
    return packed
