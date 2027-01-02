"""Begin creating an app on GitHub from a manifest."""

import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

from exactdocs.ingestion.constants._secrets import (
    APP_DESCRIPTION,
    APP_HOMEPAGE,
    APP_NAME,
    APP_NAME_BYTES,
    APP_PERMISSIONS,
    MAX_APP_NAME,
    SETUP_LIFETIME,
    SETUP_STATE_BYTES,
)
from exactdocs.ingestion.dtos import GitHubAppSetupOut, StartGitHubAppSetupCommand
from exactdocs.ingestion.errors import InvalidGitHubAppError
from exactdocs.ingestion.kinds import GitHubAppProblem
from exactdocs.ingestion.models import GitHubAppSetup, github_address
from exactdocs.ingestion.ports.driven import GitHubApp, GitHubAppRegistrar, GitHubAppStore
from exactdocs.ingestion.use_cases._github_app._known_githubs import KnownGitHubs
from exactdocs.ingestion.use_cases._github_app._setup._state_hash import state_hash
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class StartGitHubAppSetupUseCase:
    """Implements ``ports.driving.StartGitHubAppSetup``."""

    store: GitHubAppStore
    """Remembers the creation until GitHub answers."""
    clock: Clock
    """The current time."""
    github_app: GitHubApp
    """The instance's GitHub Apps."""
    registrar: GitHubAppRegistrar
    """Knows whose an account is, and which names are taken."""

    async def __call__(self, command: StartGitHubAppSetupCommand, owner: str) -> GitHubAppSetupOut:
        """Remember who starts it, and say what the browser posts to GitHub.

        The app may read contents, receives no events and is not public.

        Args:
            command: Who will own the app, and where GitHub sends the browser back to.
            owner: Names the admin and their session: only they can finish it.

        Returns:
            The form the browser posts to GitHub.
        """
        base_url = github_address(command.base_url)
        self._check_return_url(command.return_url)
        state = secrets.token_urlsafe(SETUP_STATE_BYTES)
        now = self.clock.now()
        await self.store.add_setup(
            GitHubAppSetup(
                state_hash=state_hash(state), owner=owner, base_url=base_url, created_at=now
            ),
            expired_before=now - SETUP_LIFETIME,
        )
        known = KnownGitHubs(github_app=self.github_app, registrar=self.registrar)
        account, organization = command.account, command.organization
        if account and organization is None:
            organization = await known.is_organization(base_url, account)
        # An account GitHub says nothing of is taken for an organization: a person need not name it.
        owned = f"/organizations/{account}" if account and organization is not False else ""
        return GitHubAppSetupOut(
            action=f"{base_url}{owned}/settings/apps/new?state={state}",
            manifest={
                "name": await self._name(known, base_url, account),
                "url": APP_HOMEPAGE,
                "description": APP_DESCRIPTION,
                "redirect_url": command.return_url,
                "public": False,
                "default_permissions": dict(APP_PERMISSIONS),
                "default_events": [],
            },
        )

    @staticmethod
    async def _name(known: KnownGitHubs, base_url: str, account: str | None) -> str:
        """Name the app after its account, with a random ending when that name is taken.

        Args:
            known: Says whether a name is taken.
            base_url: The GitHub to create it on.
            account: Who will own it; None when only GitHub will know.

        Returns:
            A name GitHub's page proposes; the person can change it there.
        """
        ending = f" {secrets.token_hex(APP_NAME_BYTES)}"
        if account is None:
            return f"{APP_NAME}{ending}"
        name = f"{APP_NAME} {account}"[:MAX_APP_NAME].rstrip("-")
        if not await known.is_name_taken(base_url, name):
            return name
        return f"{name[: MAX_APP_NAME - len(ending)].rstrip('-')}{ending}"

    @staticmethod
    def _check_return_url(url: str) -> None:
        """Refuse an address GitHub could not send the browser back to.

        Args:
            url: The page of this instance.

        Raises:
            InvalidGitHubAppError: It is not a plain ``http(s)`` address.
        """
        problem = GitHubAppProblem.RETURN_URL
        try:
            parts = urlsplit(url)
        except ValueError as error:
            raise InvalidGitHubAppError(problem) from error
        usable = parts.scheme in {"http", "https"} and parts.hostname
        if not usable or parts.query or parts.fragment or parts.username is not None:
            raise InvalidGitHubAppError(problem)
