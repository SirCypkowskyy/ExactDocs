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
    if len(text) > MAX_MARKUP_REASON:
        text = text[: MAX_MARKUP_REASON - 1] + "…"
    return (text,)
