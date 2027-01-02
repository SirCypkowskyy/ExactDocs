"""No GitHub App: private repositories are read with a token or a deploy key."""

from typing import Never

from exactdocs.ingestion.errors import GitHubAppNotConfiguredError
from exactdocs.ingestion.models import GitHubAppAccess, GitHubAppMatch, IssuedAccess, RepositoryUrl


class NoGitHubApp:
    """The default ``github_app`` of ``build``: the credential kind ``github_app`` is refused."""

    async def describe(self) -> tuple[()]:
        """Say that there is no app.

        Returns:
            Always empty.
        """
        return ()

    async def reach(self, client_id: str) -> Never:
        """Refuse: there is no app.

        Args:
            client_id: An app's client ID.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del client_id
        raise GitHubAppNotConfiguredError

    async def find(
        self, repository: RepositoryUrl, repository_id: int | None = None
    ) -> GitHubAppMatch:
        """Find none.

        Args:
            repository: The repository.
            repository_id: GitHub's ID of it.

        Returns:
            Always empty.
        """
        del repository, repository_id
        return GitHubAppMatch()

    async def connect(self, repository: RepositoryUrl, repository_id: int | None = None) -> Never:
        """Refuse: there is no app.

        Args:
            repository: The repository.
            repository_id: GitHub's ID of it.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del repository, repository_id
        raise GitHubAppNotConfiguredError

    async def issue(
        self, repository: RepositoryUrl, access: GitHubAppAccess, *, fresh: bool = False
    ) -> Never:
        """Refuse: there is no app.

        Args:
            repository: The repository.
            access: What the library stores.
            fresh: Ask GitHub now.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del repository, access, fresh
        raise GitHubAppNotConfiguredError

    async def confirm(self, issued: IssuedAccess, access: GitHubAppAccess) -> Never:
        """Refuse: there is no app.

        Args:
            issued: What git read with.
            access: What the library stores.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del issued, access
        raise GitHubAppNotConfiguredError
