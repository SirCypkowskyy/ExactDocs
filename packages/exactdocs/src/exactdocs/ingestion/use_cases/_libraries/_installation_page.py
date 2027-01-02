"""Find the page where the GitHub App of a library is installed."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import GetLibraryAccessQuery, GitHubAppInstallationPage
from exactdocs.ingestion.errors import (
    GitHubAppGoneError,
    GitHubAppNoAccessError,
    GitHubAppRefusedError,
)
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitHubApp,
    LibrarySources,
)
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._github_app._libraries._ids import RepositoryIds


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLibraryInstallationPageUseCase:
    """Implements ``ports.driving.GetLibraryInstallationPage``."""

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    sources: LibrarySources
    """Knows the library's repository."""
    vault: CredentialVault
    """Knows which repository that is, also after it was renamed."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetLibraryAccessQuery) -> GitHubAppInstallationPage:
        """Ask GitHub which app is, or can be, installed on the library's repository.

        Raises ``GitHubAppGoneError`` or ``GitHubAppRefusedError`` when the app of the
        repository's owner does not work any more.

        Args:
            query: The library.

        Returns:
            The page's address on GitHub, and whether the app is installed or paused there.

        Raises:
            GitHubAppNoAccessError: None of the apps can: a new one is needed.
        """
        await require_role(self.access, query.library, Access.READ)
        source = await self.sources.get(query.library.lower())
        repository_id = await RepositoryIds(vault=self.vault).of(query.library, source.url)
        found = await self.github_app.find(source.url, repository_id)
        if found.lost is not None:
            raise GitHubAppGoneError if found.deleted else GitHubAppRefusedError
        if found.installation_page is None:
            raise GitHubAppNoAccessError
        return GitHubAppInstallationPage(
            url=found.installation_page, installed=found.installed, suspended=found.suspended
        )
