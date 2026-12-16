"""Build the two driving ports that share one search use case."""

from typing import Any

from exactdocs.retrieval.use_cases._search import SearchDocsTextUseCase, SearchDocsUseCase


def search_ports(search: SearchDocsUseCase, token_budget: int | None) -> dict[str, Any]:
    """The module's two ports of one search: its results, and the same for ``search_docs``' text.

    Args:
        search: The search.
        token_budget: The operator's size of the text, in estimated tokens; ``None``: the default.

    Returns:
        ``search_docs`` and ``search_docs_text``, as ``RetrievalModule`` takes them.
    """
    return {
        "search_docs": search,
        "search_docs_text": SearchDocsTextUseCase(search=search, token_budget=token_budget),
    }
