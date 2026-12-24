"""The UTC day counts are kept by."""

from datetime import UTC, date

from exactdocs_kernel import Clock


def utc_today(clock: Clock) -> date:
    """Return today in UTC, the day counts are kept by.

    Args:
        clock: The current time.

    Returns:
        Today's UTC date.
    """
    return clock.now().astimezone(UTC).date()
