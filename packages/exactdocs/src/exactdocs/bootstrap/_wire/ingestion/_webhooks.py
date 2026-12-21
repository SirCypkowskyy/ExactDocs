"""Where ingestion keeps webhook secrets, sealed with the instance key, and remembers deliveries."""

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.secrets.constants import WEBHOOK_SECRETS_PURPOSE
from exactdocs.bootstrap.secrets.instance import secret_box
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion import WebhookStores
from exactdocs.ingestion.adapters.driven.sqlite import SqliteWebhookDeliveries, SqliteWebhookSecrets


def webhook_stores(settings: Settings, engine: AsyncEngine) -> WebhookStores:
    """Return the webhook stores in the server database.

    Args:
        settings: Runtime configuration; holds the instance key the secrets are sealed with.
        engine: The server database.

    Returns:
        The webhook secrets and the deliveries remembered.
    """
    return WebhookStores(
        secrets=SqliteWebhookSecrets(
            engine=engine, box=secret_box(settings, WEBHOOK_SECRETS_PURPOSE)
        ),
        deliveries=SqliteWebhookDeliveries(engine=engine),
    )
