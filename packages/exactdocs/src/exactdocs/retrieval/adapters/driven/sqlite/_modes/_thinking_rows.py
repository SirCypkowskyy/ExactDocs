"""How a thinking level is written to a row and read back."""

from exactdocs.retrieval.models import ThinkingLevel


def stored_thinking(text: str | None) -> ThinkingLevel | None:
    """Read a stored thinking level; one this build does not know counts as unset.

    Args:
        text: The stored ``ThinkingLevel`` value.

    Returns:
        The level, or ``None``.
    """
    return ThinkingLevel(text) if text in ThinkingLevel else None


def thinking_text(level: ThinkingLevel | None) -> str | None:
    """Write a thinking level as stored.

    Args:
        level: The level.

    Returns:
        Its value, or ``None``.
    """
    return None if level is None else level.value
