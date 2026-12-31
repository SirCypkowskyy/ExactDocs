"""Forget a stored app."""

import logging
from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import GitHubApp, GitHubAppStore
from exactdocs.ingestion.use_cases._github_app._changeable import require_changeable

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveGitHubAppUseCase:
    """Implements ``ports.driving.RemoveGitHubApp``."""

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    store: GitHubAppStore
    """Where the apps are kept."""

    async def __call__(self, client_id: str) -> None:
        """Forget the app and its key. The libraries read with it keep their versions.

        Args:
            client_id: The app's client ID.
        """
        await require_changeable(self.github_app, client_id)
        await self.store.delete(client_id)
        logger.info("GitHub App: an app was disconnected")
