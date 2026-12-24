"""``GithubApi``: one read of the GitHub API, and what a refusal means."""

from dataclasses import dataclass, field
from http import HTTPStatus

import httpx2

from exactdocs.identity.adapters.driven.oauth2 import request_json
from exactdocs.identity.errors import (
    GithubAccessDeniedError,
    ProviderAccessRevokedError,
    ProviderUnavailableError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GithubApi:
    """The GitHub API as the signed-in person sees it."""

    api_url: str
    """The canonical API URL and stable linking issuer."""
    client: httpx2.AsyncClient = field(repr=False)
    """Bootstrap's timeout-bound provider HTTP client."""

    async def _get(
        self, path: str, token: str, *, org: str | None = None
    ) -> tuple[int, httpx2.Headers, object]:
        """Read a GitHub API response, distinguishing restrictions from revocation/outage.

        Args:
            path: An internally constructed API path.
            token: The opaque access token.
            org: The configured organization for restriction messages.

        Returns:
            HTTP status, headers and JSON response.

        Raises:
            ProviderAccessRevokedError: The token is refused.
            ProviderUnavailableError: Rate limiting or server failure.
            GithubAccessDeniedError: App approval, SSO or another explicit access restriction.
        """
        status, headers, body = await request_json(
            self.client,
            "GET",
            f"{self.api_url}{path}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        )
        if status == HTTPStatus.UNAUTHORIZED:
            raise ProviderAccessRevokedError
        if status == HTTPStatus.FORBIDDEN:
            message = body.get("message", "") if isinstance(body, dict) else ""
            if (
                headers.get("x-ratelimit-remaining") == "0"
                or "retry-after" in headers
                or "rate limit" in str(message).lower()
            ):
                raise ProviderUnavailableError
            organization = org or "the configured organization"
            if headers.get("x-github-sso", "").lower().startswith("required"):
                message = f"authorize SSO for {organization}"
                raise GithubAccessDeniedError(
                    message, refusal_code=f"github_sso_required:{organization}"
                )
            if (
                "oauth app access restrictions" in str(message).lower()
                or "third-party application access" in str(message).lower()
            ):
                message = f"organization {organization} has not approved this app"
                raise GithubAccessDeniedError(
                    message, refusal_code=f"github_app_not_approved:{organization}"
                )
            message = f"organization {organization} refused access"
            raise GithubAccessDeniedError(
                message, refusal_code=f"github_access_denied:{organization}"
            )
        if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
            raise ProviderUnavailableError
        return status, headers, body
