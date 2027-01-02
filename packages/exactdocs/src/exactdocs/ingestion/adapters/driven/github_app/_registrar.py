"""``GitHubAppApiRegistrar``: which app a key belongs to, and the key of an app just created."""

import logging
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx2

from exactdocs.ingestion.adapters.driven.github_app._answers import (
    answered,
    is_organization,
    is_passing,
    owner_of,
)
from exactdocs.ingestion.adapters.driven.github_app._keys import read_private_key
from exactdocs.ingestion.adapters.driven.github_app._opener import GitHubAppOpener
from exactdocs.ingestion.constants._secrets import API_VERSION
from exactdocs.ingestion.errors import (
    GitHubAppGoneError,
    GitHubAppNoAccessError,
    GitHubAppSetupError,
    GitHubUnavailableError,
    InvalidGitHubAppError,
)
from exactdocs.ingestion.kinds import GitHubAppProblem
from exactdocs.ingestion.models import GitHubAppRegistration
from exactdocs_kernel import ValidationError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppApiRegistrar:
    """Implements ``ports.driven.GitHubAppRegistrar`` over GitHub's REST API."""

    opener: GitHubAppOpener
    """Calls GitHub as the app whose key is given."""

    async def identify(self, *, base_url: str, client_id: str, key: str) -> GitHubAppRegistration:
        """Ask GitHub, with the key, which app it belongs to.

        Args:
            base_url: The GitHub the app is registered on.
            client_id: The app's client ID.
            key: The text of its ``.pem`` file.

        Returns:
            The app.

        Raises:
            InvalidGitHubAppError: The key is not one, or no GitHub answers there.
        """
        try:
            api = self.opener.open(base_url=base_url, client_id=client_id, key=key).api
        except ValueError:
            raise InvalidGitHubAppError(GitHubAppProblem.KEY) from None
        try:
            app = answered(await api.call("GET", f"{api.api_url}/app"))
        except GitHubAppGoneError, GitHubAppNoAccessError:
            raise InvalidGitHubAppError(GitHubAppProblem.NOT_GITHUB) from None
        return self._registration(app, base_url=base_url, client_id=client_id, key=key)

    async def redeem(self, *, base_url: str, code: str) -> GitHubAppRegistration:
        """Exchange the code of an app just created for its key.

        The code alone is the proof, and it works once, so the request is not repeated. Of the
        answer only the key is kept: nobody signs in through the app, and it receives no events,
        so its client secret and webhook secret have no use.

        Args:
            base_url: The GitHub the app was created on.
            code: The code GitHub sent the browser back with.

        Returns:
            The app.

        Raises:
            GitHubAppSetupError: GitHub does not know the code (any more).
            GitHubUnavailableError: GitHub gives no usable answer.
        """
        api_url = self.opener.api_url_of(base_url)
        try:
            response = await self.opener.client.post(
                f"{api_url}/app-manifests/{quote(code, safe='')}/conversions",
                headers={
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": API_VERSION,
                },
                follow_redirects=False,
            )
        except httpx2.HTTPError as error:
            # Not the error's text: it may name the address, and the code in it.
            logger.warning("GitHub App: %s cannot be reached (%s)", api_url, type(error).__name__)
            raise GitHubUnavailableError from None
        if response.status_code != HTTPStatus.CREATED:
            logger.warning("GitHub App: the new app's code got %s", response.status_code)
            if response.status_code >= HTTPStatus.BAD_REQUEST and not is_passing(response):
                raise GitHubAppSetupError
            raise GitHubUnavailableError
        app = answered(response)
        client_id, key = app.get("client_id"), app.get("pem")
        if not isinstance(client_id, str) or not isinstance(key, str):
            raise GitHubUnavailableError
        try:
            read_private_key(key)
        except ValueError:
            raise GitHubUnavailableError from None
        return self._registration(app, base_url=base_url, client_id=client_id, key=key)

    async def is_organization(self, *, base_url: str, owner: str) -> bool | None:
        """Ask GitHub, as anyone may, whose account a name is.

        Args:
            base_url: The GitHub.
            owner: The account's name.

        Returns:
            True for an organization, False for a person; None when GitHub does not say.
        """
        api_url = self.opener.api_url_of(base_url)
        try:
            account = answered(
                await self.opener.client.get(
                    f"{api_url}/users/{quote(owner, safe='')}",
                    headers={
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": API_VERSION,
                    },
                    follow_redirects=False,
                )
            )
        except httpx2.HTTPError, ValidationError:
            return None
        return is_organization(account)

    async def is_name_taken(self, *, base_url: str, name: str) -> bool:
        """Look for the app's public page: a private app has one too, and the API does not tell.

        GitHub documents no way to ask, so this only spares the person a refused name; GitHub's
        own form has the last word.

        Args:
            base_url: The GitHub.
            name: The app's name.

        Returns:
            Whether there is such a page; False when GitHub does not answer.
        """
        slug = quote(name.lower().replace(" ", "-"), safe="")
        try:
            page = await self.opener.client.head(f"{base_url}/apps/{slug}", follow_redirects=False)
        except httpx2.HTTPError:
            return False
        return page.status_code in {HTTPStatus.OK, HTTPStatus.MOVED_PERMANENTLY}

    @staticmethod
    def _registration(
        app: dict[str, Any], *, base_url: str, client_id: str, key: str
    ) -> GitHubAppRegistration:
        """Put an app together from what GitHub says of it.

        Args:
            app: GitHub's description of the app.
            base_url: The GitHub it is on.
            client_id: Its client ID.
            key: Its key.

        Returns:
            The app.

        Raises:
            InvalidGitHubAppError: The description names no page on that GitHub: something else
                answered.
        """
        page = app.get("html_url")
        if not isinstance(page, str) or not page.startswith(f"{base_url}/"):
            raise InvalidGitHubAppError(GitHubAppProblem.NOT_GITHUB)
        name = app.get("name")
        return GitHubAppRegistration(
            base_url=base_url,
            client_id=client_id,
            private_key=key,
            name=name if isinstance(name, str) and name else client_id,
            page=page,
            owner=owner_of(app),
            organization=is_organization(app.get("owner")),
        )
