"""The calls of GitHub's REST API the app makes, and what its answers mean."""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any

import httpx2
from joserfc import jwt
from joserfc.jwk import RSAKey

from exactdocs.ingestion.adapters.driven.github_app._answers import (
    is_passing,
    refusal,
    retry_wait,
)
from exactdocs.ingestion.constants._secrets import (
    API_ATTEMPTS,
    API_RETRY_SECONDS,
    API_VERSION,
    JWT_BACKDATE,
    JWT_LIFETIME,
)
from exactdocs.ingestion.errors import GitHubAppGoneError, GitHubUnavailableError
from exactdocs.ingestion.models import AccessToken
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppApi:
    """Calls GitHub as the app; an answer it cannot use is one of the app's four errors."""

    client: httpx2.AsyncClient
    """Sends the requests, through the instance's proxy; follows no redirect by itself."""
    api_url: str
    """The API's address, without a trailing slash."""
    client_id: str
    """The app's client ID."""
    key: RSAKey = field(repr=False)
    """The app's private key."""
    clock: Clock
    """The current time."""
    pause: Callable[[float], Awaitable[None]] = field(default=asyncio.sleep, repr=False)
    """Waits some seconds before a call is made again."""

    async def call(
        self,
        method: str,
        url: str,
        *,
        body: Mapping[str, Any] | None = None,
        token: AccessToken | None = None,
    ) -> httpx2.Response:
        """Send a request, once more when GitHub is unreachable, fails or asks to wait briefly.

        Args:
            method: The HTTP method.
            url: The full address, under ``api_url``.
            body: The JSON body, if any.
            token: Asks with this installation token; None: as the app itself.

        Returns:
            A success or a redirect.

        Raises:
            refusal: ``GitHubAppRefusedError`` or ``GitHubAppNoAccessError``, for good; or
                ``GitHubAppGoneError`` when GitHub has no such app any more.
            GitHubUnavailableError: No usable answer after the last attempt.
        """
        for attempt in range(1, API_ATTEMPTS + 1):
            wait: float | None = API_RETRY_SECONDS
            try:
                response = await self.client.request(
                    method, url, json=body, headers=self._headers(token), follow_redirects=False
                )
            except httpx2.HTTPError as error:
                logger.warning(
                    "GitHub App: %s cannot be reached (%s: %s)",
                    self.api_url,
                    type(error).__name__,
                    error,
                )
            else:
                if response.status_code < HTTPStatus.BAD_REQUEST:
                    return response
                if not is_passing(response):
                    if token is None and response.status_code == HTTPStatus.NOT_FOUND:
                        await self._check_app(url)
                    raise refusal(response)
                logger.warning("GitHub App: %s answered %s", self.api_url, response.status_code)
                wait = retry_wait(response)
            if attempt == API_ATTEMPTS or wait is None:
                break
            await self.pause(wait)
        raise GitHubUnavailableError

    async def _check_app(self, missing: str) -> None:
        """Tell an app that was deleted from one that is not installed: both are answered 404.

        Args:
            missing: The address GitHub found nothing at.

        Raises:
            GitHubAppGoneError: GitHub does not know the app itself.
        """
        itself = f"{self.api_url}/app"
        if missing == itself:
            raise GitHubAppGoneError
        with contextlib.suppress(GitHubUnavailableError):  # then only the first answer counts
            await self.call("GET", itself)

    def _headers(self, token: AccessToken | None) -> dict[str, str]:
        """Name the API's version and prove who asks.

        Args:
            token: An installation token; None: the app's own proof.

        Returns:
            The headers of a request.
        """
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self._proof() if token is None else token.token}",
            "X-GitHub-Api-Version": API_VERSION,
        }

    def _proof(self) -> str:
        """Prove to be the app.

        Returns:
            A JWT signed now, valid for a few minutes.
        """
        now = self.clock.now()
        claims = {
            "iat": int((now - JWT_BACKDATE).timestamp()),
            "exp": int((now + JWT_LIFETIME).timestamp()),
            "iss": self.client_id,
        }
        return jwt.encode({"alg": "RS256"}, claims, self.key, algorithms=["RS256"])
