"""Times as the identity tables store them: fixed-width UTC text."""

from datetime import UTC, datetime


def to_stamp(moment: datetime) -> str:
    """UTC ISO 8601 with a fixed width, so comparing the text compares the instants.

    Args:
        moment: A timezone-aware time.

    Returns:
        The time as stored, e.g. ``2026-01-02T03:04:05.000000+00:00``.
    """
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def to_optional_stamp(moment: datetime | None) -> str | None:
    """Store an optional time like ``to_stamp``.

    Args:
        moment: A timezone-aware time, or ``None``.

    Returns:
        The time as stored, or ``None``.
    """
    return None if moment is None else to_stamp(moment)


def from_optional_stamp(value: str | None) -> datetime | None:
    """Read an optional stored time.

    Args:
        value: The stored ISO 8601 text, or ``None``.

    Returns:
        The time, or ``None``.
    """
    return None if value is None else datetime.fromisoformat(value)
