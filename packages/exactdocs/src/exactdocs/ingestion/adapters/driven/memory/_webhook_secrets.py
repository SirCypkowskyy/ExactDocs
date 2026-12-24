"""``InMemoryWebhookSecrets``: webhook secrets in a dict."""

from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.ingestion.models import Webhook


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryWebhookSecrets:
    """Implements ``ports.driven.WebhookSecrets``. For tests; nothing is sealed."""

    webhooks: dict[str, Webhook] = field(default_factory=dict)
    """The stored webhooks, by library ID."""

    async def save(self, webhook: Webhook) -> None:
        """Store the webhook, replacing the library's earlier one.

        Args:
            webhook: The webhook.
        """
        self.webhooks[webhook.library] = webhook

    async def get(self, library: str) -> Webhook | None:
        """Return the library's webhook, or ``None``.

        Args:
            library: The library ID.

        Returns:
            The webhook, or ``None``.
        """
        return self.webhooks.get(library)

    async def created_at(self, library: str) -> datetime | None:
        """Say when the library's webhook was created.

        Args:
            library: The library ID.

        Returns:
            When, or ``None`` without one.
        """
        found = self.webhooks.get(library)
        return None if found is None else found.created_at

    async def delete(self, library: str) -> None:
        """Forget the library's webhook.

        Args:
            library: The library ID.
        """
        self.webhooks.pop(library, None)
