"""Size the text of a search result."""

from exactdocs.retrieval.constants import WHOLE_FIRST_CHUNK_TOKEN_CAP
from exactdocs.retrieval.models import Detail, default_token_budget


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
