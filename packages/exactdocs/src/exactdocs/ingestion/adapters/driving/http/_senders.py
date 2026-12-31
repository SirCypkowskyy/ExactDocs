"""Who may send a credential with a request."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Request

from exactdocs.ingestion.dtos import CredentialIn, GitHubAppIn


@dataclass(frozen=True, slots=True, kw_only=True)
class CredentialSenders:
    """Who may send a credential: someone signed in, and an admin for the GitHub App.

    The app reads every repository it is installed on, so anyone else could import one they
    cannot open on GitHub. Checked before anything is asked of GitHub: the refusal says nothing
    about the repository.
    """

    require_session: Callable[[Request], Awaitable[object]]
    """Refuses (401) a request without a session cookie."""
    require_admin_session: Callable[[Request], Awaitable[object]]
    """Refuses also (403) an account that is not an instance admin."""

    async def check(self, credential: CredentialIn | None, request: Request) -> None:
        """Refuse a request whose caller may not send the credential it carries.

        Args:
            credential: The credential the request carries, if any.
            request: The HTTP request.
        """
        if isinstance(credential, GitHubAppIn):
            await self.require_admin_session(request)
        elif credential is not None:
            await self.require_session(request)
