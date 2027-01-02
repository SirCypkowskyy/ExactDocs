"""Say which of the instance's GitHub Apps a repository can be read with."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import AppInstallationOut, AppInstallationQuery
from exactdocs.ingestion.errors import GitHubAppUnreadableError
from exactdocs.ingestion.kinds import LostGitHubApp
from exactdocs.ingestion.models import GitHubAppMatch, RepositoryUrl
from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp, GitHubAppRegistrar
from exactdocs.ingestion.use_cases._github_app._known_githubs import KnownGitHubs
from exactdocs.ingestion.use_cases._github_app._libraries._ids import RepositoryIds


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckAppInstallationUseCase:
    """Implements ``ports.driving.CheckAppInstallation``."""

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    vault: CredentialVault
    """Knows which repository a library is read from."""
    registrar: GitHubAppRegistrar
    """Knows whose account needs a new app."""

    async def __call__(self, query: AppInstallationQuery) -> AppInstallationOut:
        """Ask GitHub now: an app is installed, uninstalled and deleted there, and tells nobody.

        Args:
            query: The repository.

        Returns:
            The app installed on it, or the one that can be.
        """
        repository = RepositoryUrl.parse(query.url)
        library, ids = query.library, RepositoryIds(vault=self.vault)
        repository_id = None if library is None else await ids.of(library, repository)
        because: LostGitHubApp | None = None
        try:
            found = await self.github_app.find(repository, repository_id)
        except GitHubAppUnreadableError:  # which one it was is not known: connecting one helps
            found, because = GitHubAppMatch(), LostGitHubApp.UNREADABLE
        if found.app is None:
            owner, _ = repository.owner_and_name
            known = KnownGitHubs(github_app=self.github_app, registrar=self.registrar)
            if found.lost:
                because = LostGitHubApp.DELETED if found.deleted else LostGitHubApp.REFUSED
            return AppInstallationOut(
                installed=False,
                lost=(found.lost.name or found.lost.client_id) if found.lost else None,
                lost_because=because,
                organization=await known.is_organization(repository.credential_scope, owner),
            )
        return AppInstallationOut(
            installed=found.installed,
            suspended=found.suspended,
            app=found.app.name,
            page=found.installation_page,
        )
