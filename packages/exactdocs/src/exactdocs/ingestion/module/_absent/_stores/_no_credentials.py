"""No credential vault: only public repositories work."""

from exactdocs.ingestion.models import Credential


class NoCredentials:
    """The default ``vault`` of ``build``: nothing is kept, so only public repositories work."""

    async def save(self, library: str, scope: str, credential: Credential) -> None:
        """Keep nothing.

        Args:
            library: The library ID.
            scope: Where the credential may be offered.
            credential: The token or deploy key.
        """
        del library, scope, credential

    async def load(self, library: str, scope: str) -> Credential | None:
        """Find nothing.

        Args:
            library: The library ID.
            scope: The library's credential scope.

        Returns:
            Always ``None``: no library has a credential.
        """
        del library, scope
        return None

    async def delete(self, library: str) -> None:
        """Forget nothing: nothing is kept.

        Args:
            library: The library ID.
        """
        del library

    async def has(self, library: str) -> bool:
        """Tell that the library has no credential.

        Args:
            library: The library ID.

        Returns:
            Always False.
        """
        del library
        return False

    async def read_by_apps(self) -> tuple[()]:
        """List nothing: nothing is kept.

        Returns:
            Always empty.
        """
        return ()
