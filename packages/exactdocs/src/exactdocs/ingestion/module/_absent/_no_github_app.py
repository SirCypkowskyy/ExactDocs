"""No GitHub App: private repositories are read with a token or a deploy key."""

from typing import Never

from exactdocs.ingestion.errors import GitHubAppNotConfiguredError
from exactdocs.ingestion.models import GitHubAppAccess, IssuedAccess, RepositoryUrl


class NoGitHubApp:
    """The default ``github_app`` of ``build``: the credential kind ``github_app`` is refused."""

    async def connect(self, repository: RepositoryUrl) -> Never:
        """Refuse: there is no app.

        Args:
            repository: The repository.

        Raises:
            GitHubAppNotConfiguredError: Always.
        """
        del repository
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
