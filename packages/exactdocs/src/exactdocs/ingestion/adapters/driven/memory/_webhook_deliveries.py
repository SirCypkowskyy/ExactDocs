"""``InMemoryWebhookDeliveries``: the deliveries already seen."""

from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.ingestion.models import WebhookDelivery


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryWebhookDeliveries:
    """Implements ``ports.driven.WebhookDeliveries``. For tests (one event loop: atomic)."""

    deliveries: dict[tuple[str, str, str], WebhookDelivery] = field(default_factory=dict)
    """The remembered deliveries, by (library, provider, delivery ID)."""

    async def record(self, delivery: WebhookDelivery, *, prune_before: datetime) -> bool:
        """Remember the delivery unless known, after forgetting the old ones.

        Args:
            delivery: The delivery.
            prune_before: Older deliveries are forgotten.

        Returns:
            True when it was not known.
        """
        for key, known in list(self.deliveries.items()):
            if known.received_at < prune_before:
                del self.deliveries[key]
        key = (delivery.library, delivery.provider.value, delivery.delivery_id)
        if key in self.deliveries:
            return False
        self.deliveries[key] = delivery
        return True

    async def forget(self, delivery: WebhookDelivery) -> None:
        """Forget the delivery.

        Args:
            delivery: The delivery.
        """
        self.deliveries.pop((delivery.library, delivery.provider.value, delivery.delivery_id), None)

    async def delete_for(self, library: str) -> None:
        """Forget every delivery of the library.

        Args:
            library: The library ID.
        """
        for key in [k for k in self.deliveries if k[0] == library]:
            del self.deliveries[key]
