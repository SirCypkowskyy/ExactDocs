"""``InMemoryGitHubAppStore``: the connected GitHub Apps in a dict."""

from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.ingestion.models import GitHubAppRegistration, GitHubAppSetup, StoredGitHubApps


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryGitHubAppStore:
    """Implements ``ports.driven.GitHubAppStore``. For tests; nothing is encrypted."""

    apps: dict[str, GitHubAppRegistration] = field(default_factory=dict)
    """The stored apps, by client ID."""
    setups: dict[str, GitHubAppSetup] = field(default_factory=dict)
    """The creations under way, by the hash of their ``state``."""

    async def load(self) -> StoredGitHubApps:
        """Return the apps.

        Returns:
            The apps and their keys.
        """
        return StoredGitHubApps(apps=tuple(self.apps.values()))

    async def save(self, registration: GitHubAppRegistration) -> None:
        """Store the app.

        Args:
            registration: The app and its key.
        """
        self.apps[registration.client_id] = registration

    async def delete(self, client_id: str) -> None:
        """Forget an app.

        Args:
            client_id: The app's client ID.
        """
        self.apps.pop(client_id, None)

    async def add_setup(self, setup: GitHubAppSetup, *, expired_before: datetime) -> None:
        """Remember a creation, and forget the expired ones.

        Args:
            setup: The creation.
            expired_before: Those started before this are forgotten.
        """
        for known in [s for s in self.setups.values() if s.created_at < expired_before]:
            del self.setups[known.state_hash]
        self.setups[setup.state_hash] = setup

    async def take_setup(self, state_hash: str) -> GitHubAppSetup | None:
        """Forget a creation and return it.

        Args:
            state_hash: The hash of its ``state``.

        Returns:
            The creation, or ``None``.
        """
        return self.setups.pop(state_hash, None)
