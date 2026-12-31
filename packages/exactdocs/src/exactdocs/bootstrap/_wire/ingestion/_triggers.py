"""Where ingestion keeps schedules, webhooks and credentials.

Webhook secrets are sealed with the instance key.
"""

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.git import WiredGitHubApp
from exactdocs.bootstrap.secrets.constants import WEBHOOK_SECRETS_PURPOSE
from exactdocs.bootstrap.secrets.instance import secret_box
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion import SecretStores
from exactdocs.ingestion.adapters.driven.dbos import DbosScheduleSwitch
from exactdocs.ingestion.adapters.driven.sqlite import (
    SqliteAutoSyncStore,
    SqliteWebhookDeliveries,
    SqliteWebhookSecrets,
)
from exactdocs.ingestion.constants import SCHEDULE
from exactdocs.ingestion.ports.driven import CredentialVault


def secret_stores(
    settings: Settings,
    engine: AsyncEngine,
    *,
    vault: CredentialVault,
    github: WiredGitHubApp,
) -> SecretStores:
    """Return the credentials, the GitHub App and the webhook stores in the server database.

    Args:
        settings: Runtime configuration; holds the instance key the secrets are sealed with.
        engine: The server database.
        vault: Where credentials are kept.
        github: The GitHub App, and what an admin connects one with.

    Returns:
        The stores.
    """
    return SecretStores(
        vault=vault,
        github_app=github.app,
        github_app_store=github.store,
        github_app_registrar=github.registrar,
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


def schedule_switch() -> DbosScheduleSwitch:
    """Return the switch of the schedule that checks those libraries.

    Returns:
        The switch.
    """
    return DbosScheduleSwitch(SCHEDULE)
