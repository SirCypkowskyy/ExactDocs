"""``GithubProvider``: sign-in with a GitHub OAuth App."""

from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from urllib.parse import urlsplit

from exactdocs.identity.adapters.driven.github._memberships import GithubMemberships
from exactdocs.identity.adapters.driven.oauth2 import OAuth2Provider, text
from exactdocs.identity.constants import OAUTH_CLIENT_POST
from exactdocs.identity.errors import ExternalSignInFailedError, ProviderUnavailableError
from exactdocs.identity.models import ExternalClaims, ExternalGrant


def github_api_url(base_url: str, api_url: str | None = None) -> str:
    """Derive the GitHub API namespace used for both calls and stable identity linking.

    Args:
        base_url: The configured web origin.
        api_url: An optional explicit API URL.

    Returns:
        The API URL without a trailing slash.
    """
    if api_url:
        return api_url.rstrip("/")
    base = base_url.rstrip("/")
    parts = urlsplit(base)
    if parts.hostname == "github.com":
        return "https://api.github.com"
    if parts.hostname and parts.hostname.endswith(".ghe.com"):
        return f"{parts.scheme}://api.{parts.netloc}"
    return f"{base}/api/v3"


@dataclass(frozen=True, slots=True, kw_only=True)
class GithubProvider(GithubMemberships):
    """Verify GitHub identity and membership using its non-expiring OAuth App token."""

    base_url: str
    """The GitHub web origin."""
    client_id: str
    """Registered OAuth App client ID."""
    client_secret: Callable[[], str | None] = field(repr=False)
    """Reads the current OAuth App secret."""
    redirect_uri: str
    """The registered browser callback."""

    def _oauth(self) -> OAuth2Provider:
        """Return the authorization-code protocol adapter for this OAuth App.

        Returns:
            The shared PKCE/code-exchange implementation.
        """
        return OAuth2Provider(
            issuer=self.api_url,
            authorization_endpoint=f"{self.base_url}/login/oauth/authorize",
            token_endpoint=f"{self.base_url}/login/oauth/access_token",
            userinfo_endpoint=f"{self.api_url}/user",
            client_id=self.client_id,
            client_secret=self.client_secret,
            redirect_uri=self.redirect_uri,
            scopes=("read:user", "read:org"),
            client=self.client,
            client_auth_method=OAUTH_CLIENT_POST,
        )

    async def authorization_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        """Build the PKCE S256 authorization URL with read:user and read:org.

        Args:
            state: The browser-bound attempt state.
            nonce: Unused by OAuth2.
            code_verifier: The secret verifier.

        Returns:
            GitHub's authorization URL.
        """
        return await self._oauth().authorization_url(
            state=state, nonce=nonce, code_verifier=code_verifier
        )

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalGrant:
        """Trade a code for an OAuth App token and verify membership before admission.

        Args:
            code: GitHub's single-use code.
            code_verifier: The server-held verifier.
            nonce: Unused by OAuth2.

        Returns:
            Current identity with its access token as the sealed revalidation credential.

        Raises:
            ExternalSignInFailedError: The exchange was refused or no access token exists.
        """
        del nonce
        status, body = await self._oauth().token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": self.redirect_uri,
            }
        )
        access = text(body, "access_token")
        if status != HTTPStatus.OK or body.get("error") is not None or access is None:
            raise ExternalSignInFailedError
        return ExternalGrant(claims=await self.verify_id_token(access), refresh_token=access)

    async def verify_id_token(self, id_token: str) -> ExternalClaims:
        """Verify the opaque access token against the GitHub user and membership APIs.

        Args:
            id_token: GitHub's opaque OAuth App token (the shared port's historic name).

        Returns:
            API URL and numeric ID identity, with verified configured team groups.

        Raises:
            ExternalSignInFailedError: The user identity is malformed.
            ProviderUnavailableError: An API response is unusable.
        """
        status, _, user = await self._get("/user", id_token)
        if status != HTTPStatus.OK or not isinstance(user, dict):
            raise ProviderUnavailableError
        identifier, login = user.get("id"), user.get("login")
        if (
            type(identifier) is not int
            or identifier <= 0
            or not isinstance(login, str)
            or not login
        ):
            raise ExternalSignInFailedError
        groups = await self._membership_groups(id_token, login)
        email = user.get("email")
        return ExternalClaims(
            issuer=self.api_url,
            subject=str(identifier),
            username=login,
            email=email if isinstance(email, str) and email else None,
            groups=frozenset(groups),
        )

    async def refresh(self, refresh_token: str, *, subject: str) -> ExternalGrant:
        """Revalidate the stored non-expiring access token and every membership.

        Args:
            refresh_token: The unsealed GitHub access token.
            subject: The numeric user ID of the linked account.

        Returns:
            Current identity and the same credential.

        Raises:
            ExternalSignInFailedError: GitHub describes a different numeric ID.
        """
        claims = await self.verify_id_token(refresh_token)
        if claims.subject != subject:
            raise ExternalSignInFailedError
        return ExternalGrant(claims=claims, refresh_token=refresh_token)
