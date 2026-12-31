"""``GitHubAppReader``: installation tokens for one repository each, kept until they expire."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from exactdocs.ingestion.adapters.driven.github_app._answers import answered, number
from exactdocs.ingestion.adapters.driven.github_app._api import GitHubAppApi
from exactdocs.ingestion.constants._secrets import MOVED_REPOSITORY, TOKEN_MARGIN
from exactdocs.ingestion.errors import (
    CredentialProblem,
    GitHubAppNoAccessError,
    GitHubAppRefusedError,
    GitHubUnavailableError,
    InvalidCredentialError,
    InvalidRepositoryUrlError,
)
from exactdocs.ingestion.models import (
    AccessToken,
    GitHubAppAccess,
    IssuedAccess,
    RepositoryUrl,
    check_credential_fits,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppReader:
    """Implements ``ports.driven.GitHubApp`` over GitHub's REST API."""

    api: GitHubAppApi
    """Calls GitHub as the app."""
    base_url: str
    """Where the repositories are (``https://github.com``), without a trailing slash."""
    _issued: dict[GitHubAppAccess, IssuedAccess] = field(
        default_factory=dict, init=False, repr=False
    )
    """The tokens still valid; in memory only."""

    async def connect(self, repository: RepositoryUrl) -> GitHubAppAccess:
        """Find the app's installation on a repository and GitHub's ID of that repository.

        Args:
            repository: The repository.

        Returns:
            What the library stores: IDs, no secret.
        """
        self._check_host(repository)
        installation, moved_to = await self._installation(repository)
        wanted = (
            {"repositories": [repository.owner_and_name[1]]}
            if moved_to is None
            else {"repository_ids": [moved_to]}
        )
        repository_id, issued = await self._mint(installation, wanted)
        access = GitHubAppAccess(installation_id=installation, repository_id=repository_id)
        self._keep(access, issued)
        return access

    async def issue(
        self, repository: RepositoryUrl, access: GitHubAppAccess, *, fresh: bool = False
    ) -> IssuedAccess:
        """Return a token that reads this one repository, a kept one while it is valid.

        Args:
            repository: The library's repository, for an app that was installed again.
            access: What ``connect`` returned.
            fresh: Ask GitHub now, also when a token is kept.

        Returns:
            The token, and the repository's address now.

        Raises:
            GitHubAppNoAccessError: The app cannot read that repository any more, also when
                another one has its name now.
        """
        kept = None if fresh else self._issued.get(access)
        if kept is not None and self._is_valid(kept):
            return kept
        self._issued.pop(access, None)  # not kept past a refusal
        wanted = {"repository_ids": [access.repository_id]}
        try:
            repository_id, issued = await self._mint(access.installation_id, wanted)
        except GitHubAppNoAccessError:
            # Uninstalled; or installed again since, which gives it another ID.
            installation, _ = await self._installation(repository)
            if installation == access.installation_id:
                raise
            repository_id, issued = await self._mint(installation, wanted)
        if repository_id != access.repository_id:
            raise GitHubAppNoAccessError
        self._keep(access, issued)
        return issued

    async def confirm(self, issued: IssuedAccess, access: GitHubAppAccess) -> bool:
        """Ask GitHub, without a new token, which repository is at the address git just read.

        Args:
            issued: What git read with.
            access: What ``connect`` returned.

        Returns:
            True for the library's own; False for another, a moved one or a refused token.
        """
        owner, name = (quote(part, safe="") for part in issued.repository.owner_and_name)
        url = f"{self.api.api_url}/repos/{owner}/{name}"
        try:
            response = await self.api.call("GET", url, token=issued.token)
        except GitHubAppNoAccessError, GitHubAppRefusedError:
            return False
        return not response.is_redirect and number(answered(response), "id") == access.repository_id

    def _check_host(self, repository: RepositoryUrl) -> None:
        """Refuse a repository that is not on the app's GitHub.

        An SSH address of the same host will do: the app reads it over https.

        Args:
            repository: The repository.

        Raises:
            InvalidCredentialError: It is on another host.
        """
        home = urlsplit(self.base_url)
        same = (
            repository.hostname == home.hostname
            if repository.transport == "ssh"
            else repository.credential_scope == f"{home.scheme}://{home.netloc}".lower()
        )
        if not same:
            raise InvalidCredentialError(CredentialProblem.APP_HOST)

    async def _installation(self, repository: RepositoryUrl) -> tuple[int, int | None]:
        """Ask GitHub for the app's installation on a repository.

        Args:
            repository: The repository.

        Returns:
            The installation's ID and, for a repository that was renamed, the repository's.

        Raises:
            GitHubUnavailableError: GitHub redirects to anything but that repository's ID.
        """
        owner, name = (quote(part, safe="") for part in repository.owner_and_name)
        url = f"{self.api.api_url}/repos/{owner}/{name}/installation"
        response = await self.api.call("GET", url)
        moved_to = None
        if response.is_redirect:
            target = urljoin(url, response.headers.get("location", ""))
            moved = MOVED_REPOSITORY.fullmatch(target.removeprefix(self.api.api_url))
            if moved is None:  # the app's JWT goes nowhere but its own API
                raise GitHubUnavailableError
            moved_to = int(moved[1])
            response = await self.api.call("GET", target)
            if response.is_redirect:
                raise GitHubUnavailableError
        return number(answered(response), "id"), moved_to

    async def _mint(self, installation: int, wanted: Mapping[str, Any]) -> tuple[int, IssuedAccess]:
        """Exchange the app's key for a token that only reads one repository's contents.

        Args:
            installation: The installation's ID.
            wanted: The repository, by name or by ID.

        Returns:
            The repository's ID and the token.

        Raises:
            GitHubUnavailableError: The answer does not name exactly one repository, or lacks a
                field: a token that may read more is not used.
        """
        response = await self.api.call(
            "POST",
            f"{self.api.api_url}/app/installations/{installation}/access_tokens",
            body={**wanted, "permissions": {"contents": "read"}},
        )
        body = answered(response)
        try:
            [found] = body["repositories"]
            expires_at = datetime.fromisoformat(body["expires_at"])
            address = RepositoryUrl.parse(f"{self.base_url}/{found['full_name']}.git")
            token = AccessToken(token=body["token"])
            repository_id = number(found, "id")
        except (
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            InvalidCredentialError,
            InvalidRepositoryUrlError,
        ):
            raise GitHubUnavailableError from None
        if expires_at.tzinfo is None:
            raise GitHubUnavailableError
        check_credential_fits(address, token)
        return repository_id, IssuedAccess(repository=address, token=token, expires_at=expires_at)

    def _is_valid(self, issued: IssuedAccess) -> bool:
        """Whether a token lasts long enough to start a fetch with it.

        Args:
            issued: The token.

        Returns:
            False from shortly before it expires.
        """
        return self.api.clock.now() + TOKEN_MARGIN < issued.expires_at

    def _keep(self, access: GitHubAppAccess, issued: IssuedAccess) -> None:
        """Keep a token for the next call, and drop the expired ones.

        Args:
            access: What it was issued for.
            issued: The token.
        """
        for old in [key for key, kept in self._issued.items() if not self._is_valid(kept)]:
            del self._issued[old]
        self._issued[access] = issued
