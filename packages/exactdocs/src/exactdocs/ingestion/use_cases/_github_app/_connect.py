"""Store an app that exists on GitHub."""

import logging
from dataclasses import dataclass

from exactdocs.ingestion.dtos import ConnectGitHubAppCommand, GitHubAppsOut
from exactdocs.ingestion.models import github_address
from exactdocs.ingestion.ports.driven import GitHubApp, GitHubAppRegistrar, GitHubAppStore
from exactdocs.ingestion.ports.driving import ListGitHubApps
from exactdocs.ingestion.use_cases._github_app._changeable import require_changeable

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectGitHubAppUseCase:
    """Implements ``ports.driving.ConnectGitHubApp``."""

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    registrar: GitHubAppRegistrar
    """Tries the key on GitHub."""
    store: GitHubAppStore
    """Where the app is kept."""
    list_github_apps: ListGitHubApps
    """Describes the apps afterwards."""

    async def __call__(self, command: ConnectGitHubAppCommand) -> GitHubAppsOut:
        """Try the app's key on GitHub, then store it; a refused one changes nothing.

        Args:
            command: The app's client ID, its key and its GitHub.

        Returns:
            The apps, without their keys.
        """
        await require_changeable(self.github_app, command.client_id)
        registration = await self.registrar.identify(
            base_url=github_address(command.base_url),
            client_id=command.client_id,
            key=command.private_key.get_secret_value(),
        )
        await self.store.save(registration)
        logger.info("GitHub App: %s is connected", registration.client_id)
        return await self.list_github_apps()
