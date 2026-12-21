"""The requester of a job no person asked for."""

from exactdocs.ingestion.models import Person


async def nobody() -> Person | None:
    """The default ``Requester``: no person asks (the command line, a test).

    Returns:
        ``None``.
    """
    return None
