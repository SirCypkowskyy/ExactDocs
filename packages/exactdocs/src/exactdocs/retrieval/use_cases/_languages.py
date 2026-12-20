"""Order a version's languages by the one a caller asked for."""

from collections.abc import Callable, Sequence

from exactdocs.retrieval.constants._queries import _LANGUAGE_ALIASES


def canonical_language(name: str) -> str:
    """Return a code language in one spelling, so `TypeScript`, `ts` and `typescript` agree.

    Args:
        name: A language name or alias.

    Returns:
        Its one spelling.
    """
    lowered = name.strip().lower()
    return _LANGUAGE_ALIASES.get(lowered, lowered)


def language_first[T](
    items: Sequence[T], languages: Callable[[T], Sequence[str]], wanted: str
) -> list[T]:
    """Put the items with code in ``wanted`` first; each group keeps its order (sort is stable).

    Args:
        items: The items, best first.
        languages: The code languages of an item.
        wanted: The language to put first.

    Returns:
        The items with code in ``wanted``, then the others.
    """
    want = canonical_language(wanted)
    return sorted(items, key=lambda i: want not in {canonical_language(x) for x in languages(i)})
