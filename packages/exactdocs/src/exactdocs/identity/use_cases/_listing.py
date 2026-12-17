"""Filtering and sorting helpers the listing use cases share."""

from datetime import UTC, datetime


def _contains(text: str, needle: str | None) -> bool:
    """Tell whether a list item passes the text filter ``q``.

    Args:
        text: The item's name.
        needle: The filter; ``None`` or blank lets everything through.

    Returns:
        Whether ``text`` contains ``needle``, in any case.
    """
    return not needle or needle.casefold() in text.casefold()


def _sortable(moment: datetime | None) -> str:
    """Return a time as text that sorts in time order.

    Args:
        moment: The time, or ``None`` (never).

    Returns:
        An ISO 8601 UTC timestamp; empty for ``None``, which sorts first.
    """
    return "" if moment is None else moment.astimezone(UTC).isoformat()
