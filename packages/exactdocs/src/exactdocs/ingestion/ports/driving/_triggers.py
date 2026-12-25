"""What starts a sync without a person: a library's scheduled check and its webhook."""

from typing import Protocol

from exactdocs.ingestion.dtos import (
    AutoSyncOut,
    DisableAutoSyncCommand,
    GetAutoSyncQuery,
    ReceiveWebhookCommand,
    SetAutoSyncCommand,
    WebhookCreated,
    WebhookOut,
    WebhookQuery,
    WebhookReceipt,
)


class GetAutoSync(Protocol):
    """Read how a library is checked on its own (``enabled`` false when it is not).

    Raises ``NotFoundError`` for an unknown library.
    """

    async def __call__(self, query: GetAutoSyncQuery) -> AutoSyncOut:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            The library's schedule.
        """
        ...


class SetAutoSync(Protocol):
    """Turn on (or change) a library's scheduled check (SYNC-02); it runs at the next tick.

    Raises ``NotFoundError`` for an unknown library and ``InvalidAutoSyncError`` for a pattern,
    retention or interval that cannot be used. Nothing is imported or removed here.
    """

    async def __call__(self, command: SetAutoSyncCommand) -> AutoSyncOut:
        """Run the use case.

        Args:
            command: The library and its schedule.

        Returns:
            The schedule as stored.
        """
        ...


class DisableAutoSync(Protocol):
    """Turn a library's scheduled check off; its versions, ``auto`` ones too, stay.

    Raises ``NotFoundError`` for an unknown library.
    """

    async def __call__(self, command: DisableAutoSyncCommand) -> AutoSyncOut:
        """Run the use case.

        Args:
            command: The library.

        Returns:
            The schedule, now off.
        """
        ...


class ReceiveWebhook(Protocol):
    """Act on a forge's push delivery: verify it, remember it, queue a ``push`` job per ref.

    Raises ``InvalidWebhookSignatureError`` (one fixed message) for a missing or wrong
    signature, an unknown forge, a library without a secret or an unknown library;
    ``MissingDeliveryIdError`` and ``InvalidWebhookPayloadError`` for a signed delivery without an
    ID or with a body its forge would not send. Does no git work.
    """

    async def __call__(self, command: ReceiveWebhookCommand) -> WebhookReceipt:
        """Run the use case.

        Args:
            command: The library and the delivery as received.

        Returns:
            Whether a job was queued, the delivery was a duplicate, or nothing was to be done.
        """
        ...


class GetWebhook(Protocol):
    """Say whether a library's webhook is on and since when (never its secret)."""

    async def __call__(self, query: WebhookQuery) -> WebhookOut:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            The webhook, without its secret.
        """
        ...


class SetWebhook(Protocol):
    """Create or rotate a library's webhook secret; the old one stops working at once."""

    async def __call__(self, query: WebhookQuery) -> WebhookCreated:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            The webhook with its new secret (shown this once).
        """
        ...


class DisableWebhook(Protocol):
    """Forget a library's webhook secret: every delivery is refused from then on."""

    async def __call__(self, query: WebhookQuery) -> WebhookOut:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            The webhook, now off.
        """
        ...
