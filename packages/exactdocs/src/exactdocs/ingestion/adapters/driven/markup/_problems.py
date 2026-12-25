"""Format distinct conversion notes as one bounded problem line."""

from collections.abc import Sequence

from exactdocs.ingestion.constants._restructuredtext import MAX_MARKUP_REASON


def markup_problem(markup: str, said: Sequence[str]) -> tuple[str, ...]:
    """Say what of a file was not converted, in one line within ``MAX_MARKUP_REASON``.

    Args:
        markup: The markup's name, the line's prefix (``reStructuredText``, ``AsciiDoc``).
        said: What was not converted, in order, possibly with repeats.

    Returns:
        One problem, or none when nothing was said.
    """
    if not said:
        return ()
    text = f"{markup}: " + "; ".join(dict.fromkeys(said))
    return (capped(text),)


def capped(text: str) -> str:
    """Cut a problem or a reason to ``MAX_MARKUP_REASON`` characters.

    Args:
        text: The line.

    Returns:
        It, ending in an ellipsis when it was longer.
    """
    return text if len(text) <= MAX_MARKUP_REASON else text[: MAX_MARKUP_REASON - 1] + "…"
