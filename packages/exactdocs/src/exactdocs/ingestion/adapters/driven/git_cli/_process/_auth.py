"""``Auth``: a credential, kept with the only host it may be offered to."""

from dataclasses import dataclass, field
from typing import Self

from exactdocs.ingestion.models import Credential, RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class Auth:
    """A credential and the only host it may be offered to."""

    credential: Credential = field(repr=False)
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
        """
        return (
            None
            if credential is None
            else cls(credential=credential, scope=repository.credential_scope)
        )
