"""Formatting helpers shared by retrieval errors."""

from exactdocs.retrieval.constants._queries import MAX_DATA_CHARS, MAX_HEADING_CHARS, MAX_HEADINGS


def data(text: str, limit: int = MAX_DATA_CHARS) -> str:
    """Quote repository text for an error message: cut the raw text first, then repr.

    Cutting before ``repr`` keeps the closing quote, so the field always ends where it seems to.

    Args:
        text: Repository text.
        limit: The most characters kept before ``...``.

    Returns:
        The text, cut and quoted.
    """
    return repr(text if len(text) <= limit else text[:limit] + "...")


def headings(path: tuple[str, ...]) -> str:
    """Quote a heading path: at most ``MAX_HEADINGS`` segments of ``MAX_HEADING_CHARS`` each.

    Args:
        path: The heading path, repository text.

    Returns:
        The quoted headings in brackets, ``...`` when some were left out.
    """
    shown = [data(h, MAX_HEADING_CHARS) for h in path[:MAX_HEADINGS]]
    return "[" + ", ".join(shown) + (", ..." if len(path) > MAX_HEADINGS else "") + "]"
