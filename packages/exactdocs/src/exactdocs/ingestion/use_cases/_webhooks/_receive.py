"""Receive a webhook delivery."""

import logging
from dataclasses import dataclass, field

from exactdocs.ingestion.constants import WEBHOOK_DELIVERY_TTL
from exactdocs.ingestion.dtos import EnqueueJobCommand, ReceiveWebhookCommand, WebhookReceipt
from exactdocs.ingestion.errors import (
    InvalidWebhookSignatureError,
    PushQueuedError,
    WebhookSecretUnreadableError,
)
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import (
    PushEvent,
    VersionOrigin,
    WebhookDelivery,
    WebhookProvider,
    parse_push,
    route_push,
    verify_webhook,
    webhook_provider,
)
from exactdocs.ingestion.ports.driven import (
    AutoSyncStore,
    LibrarySources,
    WebhookDeliveries,
    WebhookSecrets,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._shielded import forget_shielded
from exactdocs.ingestion.use_cases._webhooks._dummy import dummy_secret
from exactdocs_kernel import Clock

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReceiveWebhookUseCase:
    """Implements ``ports.driving.ReceiveWebhook``.

    A refused delivery costs one indexed read and one HMAC and writes nothing: the secret is read
    by library (an unknown one has none, and is checked against a random key all the same), the
    signature is checked over the raw body, and only then is anything in it read. An accepted
    one costs a few reads and writes: its delivery ID is recorded (a redelivery is answered
    ``duplicate``), the pushed refs routed (``route_push``), and a ``push`` job queued for each,
    a second one of a ref that already waits joining it. No git work is done here.
    """

    webhooks: WebhookSecrets
    """Where the webhook secrets are kept."""
    deliveries: WebhookDeliveries
    """The deliveries accepted lately."""
    sources: LibrarySources
    """Where a library's versions are read."""
    schedules: AutoSyncStore
    """Where a library's tag pattern is read."""
    enqueue_job: EnqueueJob
    """Queues the ``push`` jobs."""
    clock: Clock
    """Tells the time a delivery is received."""
    _dummy: str = field(default_factory=dummy_secret, repr=False)
    """Checked against when the library has no secret, so every refusal takes one HMAC."""

    async def __call__(self, command: ReceiveWebhookCommand) -> WebhookReceipt:
        """Verify the delivery, then remember it and queue what it asks for.

        Args:
            command: The library and the delivery as received.

        Returns:
            ``queued``, ``duplicate`` or ``ignored``.

        Raises:
            InvalidWebhookSignatureError: The delivery is not proven by the library's secret
                (or there is no such secret, forge or library).
        """
        library = command.library.lower()
        provider = webhook_provider(command.headers)
        try:
            webhook = await self.webhooks.get(library)
        except WebhookSecretUnreadableError:
            log.warning(
                "the webhook secret of %s cannot be read (the instance's secret key changed?): "
                "every delivery is refused until a new one is set",
                library,
            )
            webhook = None
        secret = self._dummy if webhook is None else webhook.secret
        signed = verify_webhook(
            provider or WebhookProvider.GITHUB, command.headers, command.body, secret
        )
        if webhook is None or provider is None or not signed:
            raise InvalidWebhookSignatureError
        event = parse_push(provider, command.headers, command.body)
        now = self.clock.now()
        delivery = WebhookDelivery(
            library=library, provider=provider, delivery_id=event.delivery_id, received_at=now
        )
        if not await self.deliveries.record(delivery, prune_before=now - WEBHOOK_DELIVERY_TTL):
            return WebhookReceipt(status="duplicate")
        try:
            return await self._queue(library, event)
        except BaseException:  # a cancellation too: the forge's retry is acted on
            await forget_shielded(self.deliveries, delivery)
            raise

    async def _queue(self, library: str, event: PushEvent) -> WebhookReceipt:
        """Queue a ``push`` job for each pushed ref the library follows.

        Args:
            library: The library ID.
            event: The verified delivery.

        Returns:
            ``queued`` (a ref whose push already waits counts), or ``ignored``.
        """
        wanted = route_push(
            event,
            await self.sources.imported_versions(library),
            await self.schedules.get(library),
        )
        if not wanted:
            return WebhookReceipt(status="ignored")
        job_ids: list[str] = []
        for ref in wanted:
            try:
                job = await self.enqueue_job(
                    EnqueueJobCommand(
                        kind=JobKind.PUSH,
                        library=library,
                        version=ref.name,
                        ref_kind=ref.kind,
                        origin=VersionOrigin.AUTO,
                    )
                )
            except PushQueuedError:
                continue  # a push of this ref already waits: it lists the remote when it runs
            job_ids.append(job.id)
        return WebhookReceipt(status="queued", job_ids=job_ids)
