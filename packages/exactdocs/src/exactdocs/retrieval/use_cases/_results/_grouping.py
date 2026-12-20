"""Order results by article group, each told its group."""

from collections.abc import Callable, Sequence

from exactdocs.retrieval.dtos import SearchResultOut
from exactdocs.retrieval.use_cases._results._hits import article_groups


def grouped[R: SearchResultOut](results: Sequence[R], article: Callable[[R], str]) -> list[R]:
    """Order results by article group (``ResultGrouping.ARTICLE``), each told its group.

    Args:
        results: The results, best first.
        article: The article of a result (with its library when several are searched).

    Returns:
        The same results, each article's together, best first, with ``group`` set.
    """
    order = article_groups([article(r) for r in results])
    return [results[i].model_copy(update={"group": group}) for i, group in order]
