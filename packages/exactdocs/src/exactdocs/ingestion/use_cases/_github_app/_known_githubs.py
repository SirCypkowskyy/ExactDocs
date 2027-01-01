"""Ask only what is known to be a GitHub."""

from dataclasses import dataclass

from exactdocs.ingestion.constants._secrets import GITHUB_URL
from exactdocs.ingestion.models import is_on_github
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

    async def is_organization(self, scope: str, account: str) -> bool | None:
        """Say whether an account is an organization's.

        Args:
            scope: The ``credential_scope`` of a repository of it, also one read over SSH.
            account: The account's name.

        Returns:
            False for a person's; None when that is not known.
        """
        for base_url in sorted(await self._all()):
            if is_on_github(scope, base_url):
                return await self.registrar.is_organization(base_url=base_url, owner=account)
        return None

    async def is_name_taken(self, base_url: str, name: str) -> bool:
        """Say whether an app of that name exists.

        Args:
            base_url: The GitHub.
            name: The app's name.

        Returns:
            Whether one does; False when that is not known.
        """
        return base_url in await self._all() and await self.registrar.is_name_taken(
            base_url=base_url, name=name
        )

    async def _all(self) -> set[str]:
        """List what is known to be a GitHub.

        Returns:
            Their addresses.
        """
        return {GITHUB_URL, *(app.base_url for app in await self.github_app.describe())}
