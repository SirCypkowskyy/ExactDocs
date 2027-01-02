"""Nowhere to keep a GitHub App, and nobody to ask about one."""

from datetime import datetime
from typing import Never

from exactdocs.ingestion.errors import GitHubAppNotConfiguredError
from exactdocs.ingestion.models import GitHubAppRegistration, GitHubAppSetup, StoredGitHubApps


class NoGitHubAppSetup:
    """The default store and registrar of ``build``: no app can be connected."""

    async def load(self) -> StoredGitHubApps:
        """Find nothing.

        Returns:
            Always empty.
        """
        return StoredGitHubApps()

    async def save(self, registration: GitHubAppRegistration) -> Never:
        """Refuse: an app would be lost.

        Args:
            registration: The app.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del registration
        raise GitHubAppNotConfiguredError

    async def delete(self, client_id: str) -> None:
        """Forget nothing: nothing is kept.

        Args:
            client_id: An app's client ID.
        """
        del client_id

    async def add_setup(self, setup: GitHubAppSetup, *, expired_before: datetime) -> Never:
        """Refuse: the app could not be kept.

        Args:
            setup: The creation.
            expired_before: Those started before this are forgotten.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del setup, expired_before
        raise GitHubAppNotConfiguredError

    async def take_setup(self, state_hash: str) -> None:
        """Find nothing.

        Args:
            state_hash: The hash of a ``state``.
        """
        del state_hash

    async def identify(self, *, base_url: str, client_id: str, key: str) -> Never:
        """Refuse: the app could not be kept.

        Args:
            base_url: The GitHub the app is registered on.
            client_id: The app's client ID.
            key: The text of its ``.pem`` file.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del base_url, client_id, key
        raise GitHubAppNotConfiguredError

    async def redeem(self, *, base_url: str, code: str) -> Never:
        """Refuse: the app could not be kept.

        Args:
            base_url: The GitHub the app was created on.
            code: The code GitHub sent back.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del base_url, code
        raise GitHubAppNotConfiguredError

    async def is_organization(self, *, base_url: str, owner: str) -> None:
        """Not know: GitHub is not asked.

        Args:
            base_url: The GitHub.
            owner: The account's name.
        """
        del base_url, owner

    async def is_name_taken(self, *, base_url: str, name: str) -> bool:
        """Not know: GitHub is not asked.

        Args:
            base_url: The GitHub.
            name: The app's name.

        Returns:
            False.
        """
        del base_url, name
        return False
