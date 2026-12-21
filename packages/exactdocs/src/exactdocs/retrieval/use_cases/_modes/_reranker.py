"""Pick what reranks a search."""

from collections.abc import Collection

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import RerankWith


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
