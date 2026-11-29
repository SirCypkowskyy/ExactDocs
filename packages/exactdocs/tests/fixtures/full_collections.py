"""Run the garbage collector's full collections between tests, not during them (#647, #672).

A test session keeps millions of objects alive: fastapi, fastmcp and uncalled_for cache the
endpoints and tools of every app a test builds, and those close over its container. A full
collection walks all of them while it holds the GIL, and on the 2-vCPU GCP runners that took up
to 8 s (#690). Every other thread waits meanwhile: a loopback server does not answer the test's
request in time, and a SQLite writer cannot commit while another connection's busy timeout runs
out in C.

``defer`` turns off the automatic full collections; the young generations are still collected as
usual. ``between_tests`` runs a full collection once ``EVERY_SECONDS`` have passed since the
last, so cyclic garbage is still freed, at a point where no test is waiting on anything.
"""

import gc
import time
from collections.abc import Callable

EVERY_SECONDS = 30.0
"""About as often as the collector ran full collections by itself in a CI shard."""
NEVER = 2**31 - 1
"""A threshold the count of young collections never reaches."""


class Schedule:
    """When the last full collection ran (``time.monotonic``)."""

    last = time.monotonic()


def defer() -> None:
    """Stop the automatic full collections; young ones go on."""
    young, middle, _ = gc.get_threshold()
    gc.set_threshold(young, middle, NEVER)


def between_tests(now: Callable[[], float] = time.monotonic) -> bool:
    """Run a full collection if ``EVERY_SECONDS`` have passed since the last one.

    Args:
        now: The clock.

    Returns:
        Whether it ran one.
    """
    if now() - Schedule.last < EVERY_SECONDS:
        return False
    gc.collect()
    Schedule.last = now()
    return True
