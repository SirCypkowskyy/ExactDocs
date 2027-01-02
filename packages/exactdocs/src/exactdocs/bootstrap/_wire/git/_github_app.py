"""Build the GitHub Apps private repositories are read with: the configured one and the stored."""

import httpx2
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.git._configured_app import app_opener, configured_app
from exactdocs.bootstrap._wire.git._wired_app import WiredGitHubApp
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.network.outbound import routed_transport
from exactdocs.bootstrap.secrets.constants import CREDENTIALS_KEY_PURPOSE, GITHUB_APP_PURPOSE
from exactdocs.bootstrap.secrets.instance import secret_box
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion.adapters.driven.github_app import (
    ConnectedGitHubApps,
    GitHubAppApiRegistrar,
)
from exactdocs.ingestion.adapters.driven.sqlite import SqliteCredentialVault, SqliteGitHubAppStore
from exactdocs.ingestion.constants import API_TIMEOUT
from exactdocs_kernel import SystemClock


def wire_github_app(settings: Settings, engine: AsyncEngine) -> WiredGitHubApp:
    """Build the instance's GitHub Apps; opens no connection.

    An app in the settings stands beside the stored ones; a key there that cannot be read stops
    the start (``StartupError``).

    Args:
        settings: The instance's settings: ``github_app``, the secret key, and the outbound proxy
            and CA.
        engine: The database connected apps are stored in.

    Returns:
        The apps and their store.
    """
    client = httpx2.AsyncClient(
        timeout=API_TIMEOUT,
        transport=routed_transport(outbound_network(settings.outbound)),
        follow_redirects=False,
        trust_env=False,
    )
    opener = app_opener(client)
    store = SqliteGitHubAppStore(
        engine=engine, box=secret_box(settings, GITHUB_APP_PURPOSE), clock=SystemClock()
    )
    config = settings.github_app
    app = ConnectedGitHubApps(
        store=store,
        takeovers=SqliteCredentialVault(
            engine=engine, box=secret_box(settings, CREDENTIALS_KEY_PURPOSE)
        ),
        opener=opener,
        configured=None if config is None else configured_app(config, opener),
    )
    return WiredGitHubApp(
        app=app, store=store, registrar=GitHubAppApiRegistrar(opener=opener), client=client
    )
