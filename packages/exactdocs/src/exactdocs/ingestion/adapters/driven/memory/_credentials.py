"""``InMemoryCredentialVault``: credentials in a dict."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.ingestion.errors import CredentialsRequiredError
from exactdocs.ingestion.models import AppLibrary, Credential, GitHubAppAccess


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryCredentialVault:
    """Implements ``ports.driven.CredentialVault``. For tests; nothing is encrypted."""

    credentials: dict[str, Credential] = field(default_factory=dict)
    """The stored credentials, by library ID, as given."""
    scopes: dict[str, str] = field(default_factory=dict)
    """Of the credentials saved through here."""

    async def save(self, library: str, scope: str, credential: Credential) -> None:
        """Store the library's credential.

        Args:
            library: The library ID.
            scope: Where the credential may be offered.
            credential: The token or deploy key.
        """
        self.credentials[library] = credential
        self.scopes[library] = scope

    async def load(self, library: str, scope: str) -> Credential | None:
        """Return the library's credential, or ``None``; one saved for another scope is refused.

        Args:
            library: The library ID.
            scope: The library's ``credential_scope`` now.

        Returns:
            The credential, or ``None``.

        Raises:
            CredentialsRequiredError: The credential was saved for another scope.
        """
        if self.scopes.get(library, scope) != scope:
            raise CredentialsRequiredError
        return self.credentials.get(library)

    async def delete(self, library: str) -> None:
        """Forget the library's credential.

        Args:
            library: The library ID.
        """
        self.credentials.pop(library, None)
        self.scopes.pop(library, None)

    async def has(self, library: str) -> bool:
        """Whether the library has a credential.

        Args:
            library: The library ID.

        Returns:
            True when one is stored.
        """
        return library in self.credentials

    async def read_by_apps(self) -> Sequence[AppLibrary]:
        """Pick the credentials of GitHub Apps.

        Returns:
            The libraries they read, by ID.
        """
        return [
            AppLibrary(library=library, scope=self.scopes.get(library, ""), access=kept)
            for library, kept in sorted(self.credentials.items())
            if isinstance(kept, GitHubAppAccess)
        ]
