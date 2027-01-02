"""The instance's GitHub Apps: what they are, and connecting, creating and removing it."""

from typing import Protocol

from exactdocs.ingestion.dtos import (
    AppInstallationOut,
    AppInstallationQuery,
    AppRepositoriesOut,
    ConnectGitHubAppCommand,
    FinishGitHubAppSetupCommand,
    GetLibraryAccessQuery,
    GitHubAppInstallationPage,
    GitHubAppSetupOut,
    GitHubAppsOut,
    StartGitHubAppSetupCommand,
)


class ListGitHubApps(Protocol):
    """List the instance's GitHub Apps, without asking GitHub."""

    async def __call__(self) -> GitHubAppsOut:
        """Run the use case.

        Returns:
            The apps, without their keys.
        """
        ...


class ListAppRepositories(Protocol):
    """List the repositories an app reads, as GitHub has it now; raises the app's errors."""

    async def __call__(self, client_id: str) -> AppRepositoriesOut:
        """Run the use case.

        Args:
            client_id: The app's client ID.

        Returns:
            Where it is installed, and what it reads there.
        """
        ...


class GetLibraryInstallationPage(Protocol):
    """Find the page where the app of a library is installed; for whoever may read the library.

    Raises the app's errors, ``GitHubAppNoAccessError`` when no app of the instance fits.
    """

    async def __call__(self, query: GetLibraryAccessQuery) -> GitHubAppInstallationPage:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            The page's address on GitHub, and whether the app is installed already.
        """
        ...


class CheckAppInstallation(Protocol):
    """Say which app a repository can be read with now; raises the app's errors."""

    async def __call__(self, query: AppInstallationQuery) -> AppInstallationOut:
        """Run the use case.

        Args:
            query: The repository.

        Returns:
            The app installed on it, or the one that can be.
        """
        ...


class ConnectGitHubApp(Protocol):
    """Store an app that exists on GitHub, beside the others; the same one gets the new key.

    Raises ``GitHubAppReadOnlyError`` when the configuration sets the app, and what is wrong with
    the details: ``InvalidGitHubAppError``, ``GitHubAppRefusedError``, ``GitHubUnavailableError``.
    """

    async def __call__(self, command: ConnectGitHubAppCommand) -> GitHubAppsOut:
        """Run the use case.

        Args:
            command: The app's client ID, its key and its GitHub.

        Returns:
            The apps, without their keys.
        """
        ...


class StartGitHubAppSetup(Protocol):
    """Begin creating an app on GitHub."""

    async def __call__(self, command: StartGitHubAppSetupCommand, owner: str) -> GitHubAppSetupOut:
        """Run the use case.

        Args:
            command: Who will own the app, and where GitHub sends the browser back to.
            owner: Names the admin and their session: only they can finish it.

        Returns:
            The form the browser posts to GitHub.
        """
        ...


class FinishGitHubAppSetup(Protocol):
    """Store the app GitHub just created; raises ``GitHubAppSetupError`` for anybody else's."""

    async def __call__(self, command: FinishGitHubAppSetupCommand, owner: str) -> GitHubAppsOut:
        """Run the use case.

        Args:
            command: What GitHub sent back.
            owner: Names the admin and their session, as when it was started.

        Returns:
            The apps, without their keys.
        """
        ...


class RemoveGitHubApp(Protocol):
    """Forget a stored app; raises ``GitHubAppReadOnlyError`` as ``ConnectGitHubApp``."""

    async def __call__(self, client_id: str) -> None:
        """Run the use case. The app stays on GitHub.

        Args:
            client_id: The app's client ID.
        """
        ...
