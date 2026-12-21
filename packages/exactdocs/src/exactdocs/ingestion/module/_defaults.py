"""Defaults the module's builders fall back on: open access, no requester, an unwrapped handler."""

from collections.abc import Callable

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Person
from exactdocs.ingestion.module._absent._everyone import EveryoneMayDoAnything
from exactdocs.ingestion.ports.driven import JobHandler

open_access = EveryoneMayDoAnything()


def wrapped(
    kind: JobKind,
    handler: JobHandler,
    wrap_handler: Callable[[JobKind, JobHandler], JobHandler] | None,
) -> JobHandler:
    """Wrap a handler built inside ``build``, as ``build``'s ``wrap_handler`` says.

    Args:
        kind: The handler's job kind.
        handler: The handler, as built.
        wrap_handler: Wraps it, given its kind; None: it runs as built.

    Returns:
        The handler to register for ``kind``.
    """
    return handler if wrap_handler is None else wrap_handler(kind, handler)


async def no_person() -> Person | None:
    """The default ``requester`` of ``build``: no person asks (a local process, a test).

    Returns:
        ``None``.
    """
    return None
