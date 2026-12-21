"""Turn a library's webhook off."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import WebhookOut, WebhookQuery
from exactdocs.ingestion.ports.driven import LibrarySources, WebhookSecrets


@dataclass(frozen=True, slots=True, kw_only=True)
class DisableWebhookUseCase:
    """Implements ``ports.driving.DisableWebhook``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""

    async def __call__(self, query: WebhookQuery) -> WebhookOut:
        """Forget the secret: every delivery for the library is refused from now on.

        Args:
            query: The library.

        Returns:
            The webhook, now off.
        """
        library = query.library.lower()
        await self.sources.get(library)
        await self.webhooks.delete(library)
        return WebhookOut.disabled(library)
