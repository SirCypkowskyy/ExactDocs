"""Where webhook secrets are kept and webhook deliveries remembered."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import WebhookDeliveries, WebhookSecrets


@dataclass(frozen=True, slots=True, kw_only=True)
class WebhookStores:
    """The webhook adapters ``IngestionModule.build`` takes; one left out means none is kept."""

    secrets: WebhookSecrets | None = None
    """Where webhook secrets are kept; None: no library can have one."""
    deliveries: WebhookDeliveries | None = None
    """Where deliveries are remembered; None: none is."""
