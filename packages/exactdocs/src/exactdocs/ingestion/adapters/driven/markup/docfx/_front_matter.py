"""Where the front matter of a file ends."""

from exactdocs.ingestion.constants._models import _FRONT_MATTER
from exactdocs.ingestion.models._articles._parsing._front_matter import load_front_matter


def front_matter_length(text: str) -> int:
    """Length of a text's front matter; a block that is no YAML mapping is text, as in an article.

    Args:
        text: A file's text.

    Returns:
        Its length in characters, or 0.
    """
    front = _FRONT_MATTER.match(text)
    if front is None:
        return 0
    try:
        loaded = load_front_matter(front["yaml"] or "")
    # Whatever YAML raises, the block is not front matter.
    except Exception:  # ruff: ignore[catch-exception-or-base-exception]
        return 0
    return front.end() if loaded is None or isinstance(loaded, dict) else 0
