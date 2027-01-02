"""``GitHubAppReader``: installation tokens for one repository each, kept until they expire."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from exactdocs.ingestion.adapters.driven.github_app._answers import (
    active,
    answered,
    is_organization,
    number,
    owner_of,
)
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
    GitHubAppProfile,
    IssuedAccess,
    RepositoryUrl,
    check_credential_fits,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppReader:
    """Reads repositories as one app, over GitHub's REST API."""

    api: GitHubAppApi
    """Calls GitHub as the app."""
    base_url: str
    """Where the repositories are (``https://github.com``), without a trailing slash."""
    _issued: dict[GitHubAppAccess, IssuedAccess] = field(
        default_factory=dict, init=False, repr=False
    )
    """The tokens still valid; in memory only."""

    def configured(self) -> GitHubAppProfile:
        """Describe the app as the server's configuration sets it, without asking GitHub.

        Returns:
            The app, without its key.
        """
        return GitHubAppProfile(
            base_url=self.base_url, client_id=self.api.client_id, configured=True
        )

    async def ask(self) -> GitHubAppProfile:
        """Ask GitHub which app it is; raises ``GitHubAppGoneError`` when it was deleted.

        Returns:
            The app, with its name, page and owner.

        Raises:
            GitHubUnavailableError: The answer names no page on the app's GitHub.
        """
        app = answered(await self.api.call("GET", f"{self.api.api_url}/app"))
        page, name = app.get("html_url"), app.get("name")
        if not isinstance(page, str) or not page.startswith(f"{self.base_url}/"):
            raise GitHubUnavailableError
        return GitHubAppProfile(
            base_url=self.base_url,
            client_id=self.api.client_id,
            name=name if isinstance(name, str) and name else self.api.client_id,
            page=page,
            owner=owner_of(app),
            organization=is_organization(app.get("owner")),
        )

    async def connect(
        self, repository: RepositoryUrl, repository_id: int | None = None
    ) -> GitHubAppAccess:
        """Find the app's installation on a repository and GitHub's ID of that repository.

        Args:
            repository: The repository; ``InvalidCredentialError`` when not on the app's host.
            repository_id: GitHub's ID of it, when a library is bound to it already.

        Returns:
            What the library stores: IDs, no secret.
        """
        self._check_host(repository)
        found, moved_to = await self.installation(repository, repository_id)
        installation = active(found)
        known = moved_to if repository_id is None else repository_id
        wanted = (
            {"repositories": [repository.owner_and_name[1]]}
            if known is None
            else {"repository_ids": [known]}
        )
        found_id, issued = await self._mint(installation, wanted)
        access = GitHubAppAccess(
            installation_id=installation,
            repository_id=found_id,
            client_id=self.api.client_id,
        )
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
                another one has its name now, or when the app is on another GitHub now.
        """
        if not self.reads(repository):  # its IDs name other repositories there
            raise GitHubAppNoAccessError
        kept = None if fresh else self._issued.get(access)
        if kept is not None and self._is_valid(kept):
            return kept
        self._issued.pop(access, None)  # not kept past a refusal
        wanted = {"repository_ids": [access.repository_id]}
        try:
            repository_id, issued = await self._mint(access.installation_id, wanted)
        except GitHubAppNoAccessError:
            # Uninstalled; or installed again since, which gives it another ID.
            found, _ = await self.installation(repository, access.repository_id)
            installation = active(found)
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

    def reads(self, repository: RepositoryUrl) -> bool:
        """Whether a repository is on the app's GitHub.

        An SSH address of the same host will do: the app reads it over https.

        Args:
            repository: The repository.

        Returns:
            False when it is on another host.
        """
        home = urlsplit(self.base_url)
        return (
            repository.hostname == home.hostname
            if repository.transport == "ssh"
            else repository.credential_scope == f"{home.scheme}://{home.netloc}".lower()
        )

    def _check_host(self, repository: RepositoryUrl) -> None:
        """Refuse a repository that is not on the app's GitHub.

        Args:
            repository: The repository.

        Raises:
            InvalidCredentialError: It is on another host.
        """
        if not self.reads(repository):
            raise InvalidCredentialError(CredentialProblem.APP_HOST)

    async def installation(
        self, repository: RepositoryUrl, repository_id: int | None = None
    ) -> tuple[Mapping[str, Any], int | None]:
        """Ask GitHub for the app's installation on a repository.

        Args:
            repository: The repository, on the app's GitHub.
            repository_id: GitHub's ID of it, when it is known: it is asked about instead of the
                address, which may be another repository's by now.

        Returns:
            The installation and, for a repository that was renamed, the repository's ID.

        Raises:
            GitHubUnavailableError: GitHub redirects to anything but that repository's ID.
        """
        owner, name = (quote(part, safe="") for part in repository.owner_and_name)
        asked = (
            f"repos/{owner}/{name}" if repository_id is None else f"repositories/{repository_id}"
        )
        url = f"{self.api.api_url}/{asked}/installation"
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
        return answered(response), moved_to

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
        return repository_id, IssuedAccess(
            repository=address,
            token=token,
            expires_at=expires_at,
            client_id=self.api.client_id,
            installation_id=installation,
        )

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
