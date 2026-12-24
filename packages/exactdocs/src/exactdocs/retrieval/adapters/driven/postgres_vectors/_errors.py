"""What a failure of the database says, and whether it may pass by itself."""

from sqlalchemy.exc import DBAPIError

from exactdocs.retrieval.constants._indexes._vectors import TRANSIENT_SQLSTATES


def first_line(error: DBAPIError) -> str:
    """Return the first line of what the database answered.

    Args:
        error: The failure.

    Returns:
        Its message, without PostgreSQL's detail lines.
    """
    lines = str(error.orig).strip().splitlines()
    return lines[0] if lines else type(error.orig).__name__


def transient(error: DBAPIError) -> bool:
    """Tell whether a failure may pass by itself (the server is away, a lock, a restart).

    Args:
        error: What the database answered.

    Returns:
        True when the check should be tried again later instead of given up.
    """
    sqlstate = getattr(error.orig, "sqlstate", None)
    return sqlstate is None or sqlstate.startswith(TRANSIENT_SQLSTATES)
