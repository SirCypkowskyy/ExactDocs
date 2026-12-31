"""Store the app GitHub created, with the key it hands over once."""

import hmac
import logging
from dataclasses import dataclass

from exactdocs.ingestion.constants._secrets import SETUP_LIFETIME
from exactdocs.ingestion.dtos import FinishGitHubAppSetupCommand, GitHubAppsOut
from exactdocs.ingestion.errors import GitHubAppSetupError
from exactdocs.ingestion.ports.driven import GitHubAppRegistrar, GitHubAppStore
from exactdocs.ingestion.ports.driving import ListGitHubApps
from exactdocs.ingestion.use_cases._github_app._setup._state_hash import state_hash
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishGitHubAppSetupUseCase:
    """Implements ``ports.driving.FinishGitHubAppSetup``."""

    registrar: GitHubAppRegistrar
    """Exchanges the code for the app's key."""
    store: GitHubAppStore
    """Remembers the creation, and keeps the app."""
    clock: Clock
    """The current time."""
    list_github_apps: ListGitHubApps
    """Describes the apps afterwards."""

    async def __call__(self, command: FinishGitHubAppSetupCommand, owner: str) -> GitHubAppsOut:
        """Check that this session started it, then store the app.

        The creation is forgotten first, so an answer from GitHub counts once at most.

        Args:
            command: What GitHub sent back.
            owner: Names the admin and their session, as when it was started.

        Returns:
            The apps, without their keys.

        Raises:
            GitHubAppSetupError: It is unknown, too old or was started by somebody else.
        """
        setup = await self.store.take_setup(state_hash(command.state.get_secret_value()))
        if (
            setup is None
            or not hmac.compare_digest(setup.owner.encode(), owner.encode())
            or setup.created_at + SETUP_LIFETIME < self.clock.now()
        ):
            raise GitHubAppSetupError
        registration = await self.registrar.redeem(
            base_url=setup.base_url, code=command.code.get_secret_value()
        )
        await self.store.save(registration)
        logger.info("GitHub App: %s was created and is connected", registration.client_id)
        return await self.list_github_apps()
