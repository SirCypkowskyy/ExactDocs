"""``Auth``: a credential, kept with the only host it may be offered to."""

from dataclasses import dataclass, field
from typing import Self

from exactdocs.ingestion.errors import GitHubAppNotConfiguredError
from exactdocs.ingestion.models import Credential, GitHubAppAccess, GitSecret, RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class Auth:
    """A credential and the only host it may be offered to."""

    credential: GitSecret = field(repr=False)
    """The token or deploy key; never printed."""
    scope: str
    """`scheme://host[:port]`, lower-case."""

    @classmethod
    def of(cls, repository: RepositoryUrl, credential: Credential | None) -> Self | None:
        """Pair a credential with the repository's scope.

        Args:
            repository: The repository.
            credential: The library's credential, if any.

        Returns:
            The pair, or None without a credential.

        Raises:
            GitHubAppNotConfiguredError: The library is read with a GitHub App and none is
                configured any more: with one, git is only ever given the token it issued.
        """
        if credential is None:
            return None
        if isinstance(credential, GitHubAppAccess):
            raise GitHubAppNotConfiguredError
        return cls(credential=credential, scope=repository.credential_scope)
