"""Where ingestion keeps schedules, webhooks and credentials.

Webhook secrets are sealed with the instance key.
"""

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.secrets.constants import WEBHOOK_SECRETS_PURPOSE
from exactdocs.bootstrap.secrets.instance import secret_box
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion import SecretStores
from exactdocs.ingestion.adapters.driven.sqlite import (
    SqliteAutoSyncStore,
    SqliteWebhookDeliveries,
    SqliteWebhookSecrets,
)
from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp


def secret_stores(
    settings: Settings,
    engine: AsyncEngine,
    *,
    vault: CredentialVault,
    github_app: GitHubApp | None,
) -> SecretStores:
    """Return the credentials, the GitHub App and the webhook stores in the server database.

    Args:
        settings: Runtime configuration; holds the instance key the secrets are sealed with.
        engine: The server database.
        vault: Where credentials are kept.
        github_app: Reads repositories as the GitHub App, if one is configured.

    Returns:
        The stores.
    """
    return SecretStores(
        vault=vault,
        github_app=github_app,
        webhooks=SqliteWebhookSecrets(
            engine=engine, box=secret_box(settings, WEBHOOK_SECRETS_PURPOSE)
        ),
        deliveries=SqliteWebhookDeliveries(engine=engine),
    )


def auto_sync_store(engine: AsyncEngine) -> SqliteAutoSyncStore:
    """Return the store of the libraries checked on their own.

    Args:
        engine: The server database.

    Returns:
        The schedules.
    """
    return SqliteAutoSyncStore(engine=engine)
