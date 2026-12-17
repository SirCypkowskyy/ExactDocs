"""The failed sign-in throttle, as the password use cases clear and forget it."""

import logging
from collections.abc import Awaitable, Callable

from exactdocs.identity.dtos import ThrottleReset
from exactdocs.identity.ports.driven import FailedSignInLog

logger = logging.getLogger(__name__)


async def clear_throttle(failures: FailedSignInLog, username: str) -> ThrottleReset:
    """Drop a username's sign-in throttle count and every address remembered for it.

    The client addresses' own counts and other usernames' stay. A throttle that is busy or
    fails does not raise: the result says so (the worse of the two steps), and clearing again
    is safe.

    Args:
        failures: The sign-in throttle.
        username: The (normalised) username.

    Returns:
        ``cleared``, ``busy`` (the log skipped a step) or ``failed`` (a step raised).
    """
    count = await forget_throttle(
        lambda: failures.forget(f"username:{username}"), "a username's count was not reset"
    )
    remembered = await forget_throttle(
        lambda: failures.forget_remembered(username),
        "a username's remembered sign-ins were not forgotten",
    )
    # The worse of the two: either one left undone is worth a warning.
    outcomes = {count, remembered}
    return "failed" if "failed" in outcomes else "busy" if "busy" in outcomes else "cleared"


async def forget_throttle(forget: Callable[[], Awaitable[bool]], what: str) -> ThrottleReset:
    """Await one of the throttle's forgets, reporting rather than raising a failure.

    Args:
        forget: Starts the forget; called inside the ``try``, so a forget that raises
            before it awaits anything is reported too.
        what: What stays when it fails, for the log.

    Returns:
        ``cleared``, ``busy`` (the log skipped it) or ``failed`` (the log raised).
    """
    try:
        cleared = await forget()
    except Exception as error:  # ruff: ignore[catch-exception-or-base-exception] - the account changed already
        # No traceback: the change worked, and one would read as if it had not.
        logger.warning("Sign-in throttle failed: %s (%s)", what, type(error).__name__)
        return "failed"
    return "cleared" if cleared else "busy"
