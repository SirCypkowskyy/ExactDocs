"""SQLite connections that a cancelled caller leaves closed."""

import asyncio
import logging
from typing import Any

import aiosqlite

logger = logging.getLogger(__name__)


_closing: set[asyncio.Future[None]] = set()  # the closes of cancelled connects, until done


async def _connect_closed_if_cancelled(
    database: str,
    **kwargs: Any,  # ruff: ignore[any-type]
) -> aiosqlite.Connection:
    """``aiosqlite.connect``, but a caller cancelled while it connects leaves nothing open (#630).

    aiosqlite answers that cancellation by stopping its worker thread, which still opens the
    ``sqlite3.Connection``, and nobody closes it: the pool never got it, so ``engine.dispose()``
    cannot either. A background task the server cancels as it stops (the nightly upkeep, the
    sign-in revalidation) can be opening its connection just then. So the connect runs as a task of
    its own, shielded; a cancelled caller waits for it (milliseconds), closes it, then is cancelled.

    Args:
        database: The database file, as SQLAlchemy passes it.
        kwargs: ``sqlite3.connect``'s other arguments, as SQLAlchemy passes them.

    Returns:
        The connection.

    Raises:
        CancelledError: The caller was cancelled; the connection is closed by then.
    """
    connection = aiosqlite.connect(database, **kwargs)
    # As SQLAlchemy's own connect does (aiosqlite 0.22 keeps its worker thread here).
    connection._thread.daemon = True  # ruff: ignore[private-member-access]
    opening = asyncio.ensure_future(connection)
    try:
        return await asyncio.shield(opening)
    except asyncio.CancelledError:
        closing = asyncio.ensure_future(_close_once_open(opening))
        _closing.add(closing)
        closing.add_done_callback(_closing.discard)
        await asyncio.shield(closing)
        raise


async def _close_once_open(opening: asyncio.Future[aiosqlite.Connection]) -> None:
    """Close a connection its caller no longer waits for, once it is open; log a failure.

    Args:
        opening: The connect that is still running.
    """
    try:
        await (await opening).close()
    except Exception:
        logger.warning(
            "closing a SQLite connection whose opener was cancelled failed", exc_info=True
        )


def sqlite_connect_args() -> dict[str, Any]:
    """The SQLite engines' connect arguments (``open_database`` says why no ``isolation_level``).

    Returns:
        A new dict for ``create_async_engine``'s ``connect_args``.
    """
    return {"isolation_level": None, "async_creator_fn": _connect_closed_if_cancelled}
