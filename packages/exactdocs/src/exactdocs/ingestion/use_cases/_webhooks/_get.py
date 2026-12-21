"""Read a library's webhook."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import WebhookOut, WebhookQuery
from exactdocs.ingestion.ports.driven import LibrarySources, WebhookSecrets


@dataclass(frozen=True, slots=True, kw_only=True)
class GetWebhookUseCase:
    """Implements ``ports.driving.GetWebhook``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""

    async def __call__(self, query: WebhookQuery) -> WebhookOut:
        """Say whether the library's webhook is on and since when; the secret is not opened.

        Args:
            query: The library.

        Returns:
            The webhook, without its secret.
        """
        library = query.library.lower()
        await self.sources.get(library)  # an unknown library is not found
        created_at = await self.webhooks.created_at(library)
        if created_at is None:
            return WebhookOut.disabled(library)
        return WebhookOut(library=library, enabled=True, created_at=created_at)
