"""No delivery log: no webhook delivery is remembered."""

from datetime import datetime

from exactdocs.ingestion.models import WebhookDelivery


class NoDeliveries:
    """The default ``webhook_deliveries`` of ``build``: nothing is remembered."""

    async def record(self, delivery: WebhookDelivery, *, prune_before: datetime) -> bool:
        """Remember nothing: every delivery is new.

        Args:
            delivery: The delivery.
            prune_before: Unused.

        Returns:
            Always True.
        """
        del delivery, prune_before
        return True

    async def forget(self, delivery: WebhookDelivery) -> None:
        """Forget nothing.

        Args:
            delivery: The delivery.
        """
        del delivery

    async def delete_for(self, library: str) -> None:
        """Forget nothing.

        Args:
            library: The library ID.
        """
        del library
