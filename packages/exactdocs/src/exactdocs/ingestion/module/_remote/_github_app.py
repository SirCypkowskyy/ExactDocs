"""The instance's GitHub App: saying what it is, and connecting, creating and removing it."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._absent._stores._no_github_app_setup import NoGitHubAppSetup
from exactdocs.ingestion.module._inputs import SecretStores
from exactdocs.ingestion.ports.driving import (
    CheckAppInstallation,
    ConnectGitHubApp,
    FinishGitHubAppSetup,
    ListAppRepositories,
    ListGitHubApps,
    RemoveGitHubApp,
    StartGitHubAppSetup,
)
from exactdocs.ingestion.use_cases import (
    CheckAppInstallationUseCase,
    ConnectGitHubAppUseCase,
    FinishGitHubAppSetupUseCase,
    ListAppRepositoriesUseCase,
    ListGitHubAppsUseCase,
    RemoveGitHubAppUseCase,
    StartGitHubAppSetupUseCase,
)
from exactdocs.ingestion.use_cases._github_app._libraries._owners import RepositoryOwners
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppPorts:
    """The ports about the app itself."""

    check_app_installation: CheckAppInstallation
    """Says which app a repository can be read with."""
    connect_github_app: ConnectGitHubApp
    """Stores an app that exists on GitHub."""
    finish_github_app_setup: FinishGitHubAppSetup
    """Stores the app GitHub just created."""
    list_github_apps: ListGitHubApps
    """Lists the instance's apps."""
    list_app_repositories: ListAppRepositories
    """Lists the repositories an app reads."""
    remove_github_app: RemoveGitHubApp
    """Forgets the stored app."""
    start_github_app_setup: StartGitHubAppSetup
    """Begins creating an app on GitHub."""

    @classmethod
    def build(cls, *, fallbacks: Fallbacks, stores: SecretStores, clock: Clock) -> Self:
        """Build the ports over the app's adapters.

        Args:
            fallbacks: The shared adapters: the libraries, credentials and the app.
            stores: Where a connected app is kept, and what gets to know one.
            clock: Tells the time.

        Returns:
            The ports.
        """
        absent = NoGitHubAppSetup()
        app = fallbacks.github_app
        store = stores.github_app_store or absent
        registrar = stores.github_app_registrar or absent
        list_github_apps = ListGitHubAppsUseCase(
            github_app=app,
            vault=fallbacks.vault,
            owners=RepositoryOwners(known=fallbacks.known_libraries),
        )
        return cls(
            check_app_installation=CheckAppInstallationUseCase(
                github_app=app, vault=fallbacks.vault, registrar=registrar
            ),
            connect_github_app=ConnectGitHubAppUseCase(
                github_app=app, registrar=registrar, store=store, list_github_apps=list_github_apps
            ),
            finish_github_app_setup=FinishGitHubAppSetupUseCase(
                registrar=registrar,
                store=store,
                clock=clock,
                list_github_apps=list_github_apps,
            ),
            list_github_apps=list_github_apps,
            list_app_repositories=ListAppRepositoriesUseCase(
                github_app=app, vault=fallbacks.vault, known=fallbacks.known_libraries
            ),
            remove_github_app=RemoveGitHubAppUseCase(github_app=app, store=store),
            start_github_app_setup=StartGitHubAppSetupUseCase(
                github_app=app, registrar=registrar, store=store, clock=clock
            ),
        )
