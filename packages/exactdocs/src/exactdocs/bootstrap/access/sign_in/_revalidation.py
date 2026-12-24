"""The loop that checks external identities again while the server runs."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from exactdocs.bootstrap.access.constants import SIGN_IN_STOP_SECONDS
from exactdocs.identity.ports.driving import RevalidateExternalAccounts

logger = logging.getLogger(__name__)


@asynccontextmanager
async def revalidating(
    revalidate: RevalidateExternalAccounts, *, every: float
) -> AsyncGenerator[None]:
    """Check due external identities in the background, every ``every`` seconds, while serving.

    A failing pass is logged and the next one runs on time. Access fails closed without this
    loop too (sessions and tokens check ``access_until``); it is what moves access forward.

    Args:
        revalidate: The identity domain's revalidation.
        every: Seconds between passes.

    Yields:
        Nothing: the block runs while the passes go on.
    """

    async def loop() -> None:
        """Run a pass, then wait, until cancelled."""
        while True:
            try:
                report = await revalidate()
            except Exception:
                logger.exception("revalidating external sign-ins failed; retried on the next pass")
            else:
                if report.revoked or report.unreachable:
                    logger.info(
                        "external sign-ins revalidated: %d extended, %d revoked, %d unreachable",
                        report.extended,
                        report.revoked,
                        report.unreachable,
                    )
            await asyncio.sleep(every)

    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        task.cancel()
        # Bounded, and never raising: a pass that does not stop must not hold the server's stop.
        done, _ = await asyncio.wait({task}, timeout=SIGN_IN_STOP_SECONDS)
        if not done:
            logger.warning("a revalidation pass did not stop in time; the server stops without it")
