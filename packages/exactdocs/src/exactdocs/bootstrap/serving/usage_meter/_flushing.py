"""Writes the counts in the background, and once more at the end."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from exactdocs.bootstrap.cancellation import being_cancelled
from exactdocs.bootstrap.serving.constants import USAGE_STOP_SECONDS
from exactdocs.usage.dtos import FlushUsageCommand
from exactdocs.usage.ports.driving import FlushUsage

logger = logging.getLogger(__name__)


@asynccontextmanager
async def flushing(flush: FlushUsage, *, every: float) -> AsyncGenerator[None]:
    """Write the usage counts every ``every`` seconds while the block runs, and once at the end.

    A write that fails keeps its counts for the next one (logged). The last write waits at most
    ``USAGE_STOP_SECONDS``; what it could not write is lost, and logged.

    Args:
        flush: The usage domain's write of the pending counts.
        every: Seconds between writes.

    Yields:
        Nothing: the block runs while the writes go on.
    """

    async def loop() -> None:
        """Write the counts, then wait, until cancelled."""
        while True:
            await asyncio.sleep(every)
            try:
                await flush(FlushUsageCommand())
            except Exception:
                if being_cancelled():  # the error replaced the server's stop: stop all the same
                    raise
                logger.warning("writing the usage counts failed; retried soon", exc_info=True)

    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=USAGE_STOP_SECONDS)
        if done and not task.cancelled() and (error := task.exception()) is not None:
            logger.warning("writing the usage counts failed while it stopped", exc_info=error)
        try:
            async with asyncio.timeout(USAGE_STOP_SECONDS):
                await flush(FlushUsageCommand())
        except Exception:
            logger.warning("the last usage counts could not be written", exc_info=True)
