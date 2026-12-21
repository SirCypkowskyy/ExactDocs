"""A library's webhook: its secret, and the deliveries a forge sends to it."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.ports.driving import (
    DisableWebhook,
    EnqueueJob,
    GetWebhook,
    ReceiveWebhook,
    SetWebhook,
)
from exactdocs.ingestion.use_cases import (
    DisableWebhookUseCase,
    GetWebhookUseCase,
    ReceiveWebhookUseCase,
    SetWebhookUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class Webhooks:
    """The ports of a library's webhook."""

    get_webhook: GetWebhook
    """Says whether a library's webhook is on."""
    set_webhook: SetWebhook
    """Creates or rotates a library's webhook secret."""
    disable_webhook: DisableWebhook
    """Forgets a library's webhook secret."""
    receive_webhook: ReceiveWebhook
    """Verifies a forge's push delivery and queues its ``push`` jobs."""

    @classmethod
    def build(cls, *, fallbacks: Fallbacks, clock: Clock, enqueue_job: EnqueueJob) -> Self:
        """Build the ports.

        Args:
            fallbacks: The shared adapters: sources, schedules, secrets and deliveries.
            clock: Tells the time.
            enqueue_job: Queues the ``push`` jobs.

        Returns:
            The ports.
        """
        sources, webhooks = fallbacks.sources, fallbacks.webhooks
        return cls(
            get_webhook=GetWebhookUseCase(sources=sources, webhooks=webhooks),
            set_webhook=SetWebhookUseCase(sources=sources, webhooks=webhooks, clock=clock),
            disable_webhook=DisableWebhookUseCase(sources=sources, webhooks=webhooks),
            receive_webhook=ReceiveWebhookUseCase(
                webhooks=webhooks,
                deliveries=fallbacks.deliveries,
                sources=sources,
                schedules=fallbacks.schedules,
                enqueue_job=enqueue_job,
                clock=clock,
            ),
        )
