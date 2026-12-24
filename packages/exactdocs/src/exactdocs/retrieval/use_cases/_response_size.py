"""How much text a search response carries."""

from exactdocs.retrieval.constants._queries import (
    POINTER_TEXT,
    SECTION_FRAMING_CHARS,
    WHOLE_FIRST_CHUNK_TOKEN_CAP,
)
from exactdocs.retrieval.dtos import DocSectionOut
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.models import default_token_budget


def section_cost(section: DocSectionOut) -> int:
    """Characters a section takes in the payload: its parts plus the fixed framing.

    Args:
        section: The section.

    Returns:
        Its size in characters.
    """
    pointer = len(POINTER_TEXT) if section.too_large else 0
    return (
        SECTION_FRAMING_CHARS
        + len(section.title)
        + len(section.source)
        + len(section.chunk_id)
        + len(section.content)
        + pointer
    )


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
        if detail == Detail.DETAILED
        else default_token_budget(reranked=reranked)
    )
