"""Create or rotate a library's webhook secret."""

import secrets
from dataclasses import dataclass

from exactdocs.ingestion.constants import WEBHOOK_SECRET_BYTES
from exactdocs.ingestion.dtos import WebhookCreated, WebhookQuery
from exactdocs.ingestion.models import Webhook
from exactdocs.ingestion.ports.driven import LibrarySources, WebhookSecrets
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class SetWebhookUseCase:
    """Implements ``ports.driving.SetWebhook``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""
    clock: Clock
    """Tells the time the secret was created."""

    async def __call__(self, query: WebhookQuery) -> WebhookCreated:
        """Make a new secret (``WEBHOOK_SECRET_BYTES`` random bytes, URL-safe) and store it.

        It replaces the library's previous secret at once: a delivery signed with that one is
        refused from now on.

        Args:
            query: The library.

        Returns:
            The webhook with its secret, shown this once.
        """
        library = query.library.lower()
        await self.sources.get(library)
        webhook = Webhook(
            library=library,
            secret=secrets.token_urlsafe(WEBHOOK_SECRET_BYTES),
            created_at=self.clock.now(),
        )
        await self.webhooks.save(webhook)
        return WebhookCreated.created(webhook)
