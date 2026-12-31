"""Ask only what is known to be a GitHub."""

from dataclasses import dataclass

from exactdocs.ingestion.constants._secrets import GITHUB_URL
from exactdocs.ingestion.ports.driven import GitHubApp, GitHubAppRegistrar


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownGitHubs:
    """What any visitor of a GitHub may ask it, for an address that may name any server.

    Only github.com and a GitHub an app is connected for are asked.
    """

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    registrar: GitHubAppRegistrar
    """Asks GitHub."""

    async def is_organization(self, base_url: str, account: str) -> bool | None:
        """Say whether an account is an organization's.

        Args:
            base_url: The GitHub.
            account: The account's name.

        Returns:
            False for a person's; None when that is not known.
        """
        if not await self._has(base_url):
            return None
        return await self.registrar.is_organization(base_url=base_url, owner=account)

    async def is_name_taken(self, base_url: str, name: str) -> bool:
        """Say whether an app of that name exists.

        Args:
            base_url: The GitHub.
            name: The app's name.

        Returns:
            Whether one does; False when that is not known.
        """
        return await self._has(base_url) and await self.registrar.is_name_taken(
            base_url=base_url, name=name
        )

    async def _has(self, base_url: str) -> bool:
        """Say whether an address is a GitHub's.

        Args:
            base_url: The address.

        Returns:
            Whether it is known to be.
        """
        return base_url in {GITHUB_URL, *(app.base_url for app in await self.github_app.describe())}
