"""No webhook secret store: no library can have a webhook."""

from datetime import datetime

from exactdocs.ingestion.models import Webhook


class NoWebhooks:
    """The default ``webhooks`` of ``build``: no library has a secret, so every delivery fails."""

    async def save(self, webhook: Webhook) -> None:
        """Refuse: without a store a secret would be shown that never works.

        Args:
            webhook: The webhook.

        Raises:
            NotImplementedError: Always.
        """
        del webhook
        message = "no webhook store was given to IngestionModule.build"
        raise NotImplementedError(message)

    async def get(self, library: str) -> Webhook | None:
        """Find nothing.

        Args:
            library: The library ID.

        Returns:
            Always ``None``.
        """
        del library
        return None

    async def created_at(self, library: str) -> datetime | None:
        """Find nothing.

        Args:
            library: The library ID.

        Returns:
            Always ``None``.
        """
        del library
        return None

    async def delete(self, library: str) -> None:
        """Forget nothing: nothing is kept.

        Args:
            library: The library ID.
        """
        del library
