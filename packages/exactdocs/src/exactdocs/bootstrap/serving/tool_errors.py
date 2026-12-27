"""What an agent reads when a tool fails for a reason that is no domain error (#1200)."""

import logging
import secrets
import sqlite3

from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from exactdocs.bootstrap.serving.constants import (
    INTERNAL_TOOL_ERROR,
    REQUEST_ID_BYTES,
    UNAVAILABLE_TOOL_ERROR,
)

logger = logging.getLogger(__name__)


def unexpected_tool_error(tool: str, error: BaseException) -> str:
    """Log an unexpected failure under a reference and say whether to call the tool again.

    The error's own text stays in the log: it may hold internals (SQL, paths, addresses).

    Args:
        tool: The tool's name.
        error: What the tool raised.

    Returns:
        A code, the advice and the reference, for the agent.
    """
    reference = secrets.token_hex(REQUEST_ID_BYTES)
    passing = _is_passing(error)
    logger.error(
        "tool %s failed (reference %s, %s)",
        tool,
        reference,
        "passing" if passing else "unexpected",
        exc_info=error,
    )
    text = UNAVAILABLE_TOOL_ERROR if passing else INTERNAL_TOOL_ERROR
    return text.format(reference=reference)


def _is_passing(error: BaseException) -> bool:
    """Tell whether the same call may work in a moment: a timeout, or a busy or lost database.

    Args:
        error: What the tool raised; its causes are looked at too.

    Returns:
        True when an error of the chain is a passing one.
    """
    seen: set[int] = set()
    link: BaseException | None = error
    while link is not None and id(link) not in seen:
        seen.add(id(link))
        if isinstance(link, TimeoutError | ConnectionError | PoolTimeoutError):
            return True
        if isinstance(link, DBAPIError) and link.connection_invalidated:
            return True
        if isinstance(link, OperationalError) and not isinstance(
            link.orig, sqlite3.OperationalError
        ):
            return True  # PostgreSQL: the server is gone, restarting or out of connections
        if isinstance(link, sqlite3.OperationalError):
            return "locked" in str(link) or "busy" in str(link)
        link = link.__cause__ or link.__context__
    return False
