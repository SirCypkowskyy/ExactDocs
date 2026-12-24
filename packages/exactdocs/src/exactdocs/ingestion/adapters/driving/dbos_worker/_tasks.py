"""Cancel tasks and settle what they ended with."""

import asyncio
import logging

log = logging.getLogger(__name__)


def request_cancel(tasks: set[asyncio.Task[None]]) -> None:
    """Ask the tasks to cancel, without waiting: this cannot be interrupted half done.

    Args:
        tasks: The tasks.
    """
    for task in tasks:
        task.cancel()


def ignore_error(task: asyncio.Task[None]) -> None:
    """Retrieve the error a task ended with, so asyncio does not log it as never retrieved.

    The worker's tasks log their own errors, and a task it cancels may end with one while
    nobody waits for it any more (its caller's wait was cut short).

    Args:
        task: The task, done.
    """
    if not task.cancelled():
        task.exception()


def log_failed(task: asyncio.Task[None], what: str) -> None:
    """Log the error a finished task ended with, if any (its caller raises another one).

    Args:
        task: The task.
        what: What failed, for the log.
    """
    if task.done() and not task.cancelled() and (error := task.exception()) is not None:
        log.error(what, exc_info=error)
