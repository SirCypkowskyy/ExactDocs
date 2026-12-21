"""Clean-ups a cancellation cannot cut short: discarding a failed publish, forgetting a delivery."""

import asyncio
import logging

from exactdocs.ingestion.models import WebhookDelivery
from exactdocs.ingestion.ports.driven import ChunkIndex, VersionPublisher, WebhookDeliveries

log = logging.getLogger(__name__)


async def discard_shielded(
    versions: VersionPublisher, index: ChunkIndex, library: str, manifest_id: str | None
) -> None:
    """Discard what a failed publish left pending; the cancellation that got here cannot stop it.

    Run as a task of its own and shielded, so that the clean-up is not cut short. A failing
    clean-up is logged, never hides the cause.

    Args:
        versions: Discards the pending manifests.
        index: Discards the pending chunks.
        library: The library ID.
        manifest_id: Only this manifest's; ``None`` for all of the library's.
    """

    async def discard() -> None:
        """Discard, logging a failure instead of raising it."""
        try:
            await discard_pending(versions, index, library, manifest_id)
        except Exception:
            log.exception("could not discard the pending import of %s", library)

    cleanup = asyncio.ensure_future(discard())
    _cleanups.add(cleanup)
    cleanup.add_done_callback(_cleanups.discard)
    await asyncio.shield(cleanup)


_cleanups: set[asyncio.Future[None]] = set()  # the loop holds tasks weakly


async def discard_pending(
    versions: VersionPublisher, index: ChunkIndex, library: str, manifest_id: str | None
) -> None:
    """Delete the pending chunks, then the pending manifests (the order matters, see the port).

    Both are attempted whatever happens to the first; the first error is raised afterwards.

    Args:
        versions: Discards the pending manifests.
        index: Discards the pending chunks.
        library: The library ID.
        manifest_id: Only this manifest's; ``None`` for all of the library's.
    """
    errors: list[Exception] = []
    for discard in (index.discard, versions.discard):
        try:
            await discard(manifest_id=manifest_id, library=library)
        except Exception as error:
            log.exception("discarding pending data of %s failed", library)
            errors.append(error)
    if errors:
        raise errors[0]


async def forget_shielded(deliveries: WebhookDeliveries, delivery: WebhookDelivery) -> None:
    """Forget a delivery nothing was queued for; the cancellation that got here cannot stop it.

    Run as a task of its own and shielded, as ``discard_shielded`` is. A failure is logged,
    never hides the cause.

    Args:
        deliveries: The deliveries accepted lately.
        delivery: The delivery to forget.
    """

    async def forget() -> None:
        """Forget, logging a failure instead of raising it."""
        try:
            await deliveries.forget(delivery)
        except Exception:
            log.exception("could not forget the webhook delivery %s", delivery.delivery_id)

    cleanup = asyncio.ensure_future(forget())
    _cleanups.add(cleanup)
    cleanup.add_done_callback(_cleanups.discard)
    await asyncio.shield(cleanup)
