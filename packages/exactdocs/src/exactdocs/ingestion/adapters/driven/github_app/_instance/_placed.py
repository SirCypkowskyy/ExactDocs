"""What GitHub says of each app and a repository, put together into one answer."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.adapters.driven.github_app._reader import GitHubAppReader
from exactdocs.ingestion.errors import (
    GitHubAppGoneError,
    GitHubAppNoAccessError,
    GitHubAppRefusedError,
    GitHubUnavailableError,
)
from exactdocs.ingestion.kinds import AppStanding
from exactdocs.ingestion.models import GitHubAppMatch, GitHubAppProfile, RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class Placed:
    """One app, and where it stands with a repository."""

    client_id: str
    """The app."""
    app: GitHubAppProfile | None = None
    """What GitHub says of it; None: it does not work any more."""
    standing: AppStanding = AppStanding.ABSENT
    """Whether it is installed on the repository."""
    page: str | None = None
    """GitHub's page of that installation, when it is installed."""
    unknown: bool = False
    """GitHub could not say anything of it now: it may be the one that reads the repository."""
    deleted: bool = False
    """It was deleted on GitHub; False without ``app``: GitHub refuses its key."""

    @classmethod
    async def ask(
        cls, reader: GitHubAppReader, repository: RepositoryUrl, repository_id: int | None = None
    ) -> Self:
        """Ask GitHub about an app and a repository on its host.

        Args:
            reader: The app.
            repository: The repository.
            repository_id: GitHub's ID of it, when it is known.

        Returns:
            Where the app stands with it.
        """
        client_id = reader.api.client_id
        try:
            app = await reader.ask()
            standing, page = await cls._standing(reader, repository, repository_id)
        except (GitHubAppGoneError, GitHubAppRefusedError) as lost:
            return cls(client_id=client_id, deleted=isinstance(lost, GitHubAppGoneError))
        except GitHubUnavailableError:
            return cls(client_id=client_id, unknown=True)
        return cls(client_id=client_id, app=app, standing=standing, page=page)

    @staticmethod
    async def _standing(
        reader: GitHubAppReader, repository: RepositoryUrl, repository_id: int | None
    ) -> tuple[AppStanding, str | None]:
        """Ask GitHub whether an app is installed on a repository, and not paused there.

        Args:
            reader: The app.
            repository: The repository.
            repository_id: GitHub's ID of it, when it is known.

        Returns:
            Where it stands, and the page where its installation is changed.
        """
        try:
            found, _ = await reader.installation(repository, repository_id)
        except GitHubAppNoAccessError:
            return AppStanding.ABSENT, None
        paused, page = found.get("suspended_at") is not None, found.get("html_url")
        there = isinstance(page, str) and page.startswith(f"{reader.base_url}/")
        return AppStanding.SUSPENDED if paused else AppStanding.INSTALLED, page if there else None

    @staticmethod
    def match(
        owner: str, found: Sequence[Placed], known: Mapping[str, GitHubAppProfile]
    ) -> GitHubAppMatch:
        """Choose the app to read a repository with.

        Args:
            owner: The repository's owner.
            found: Where each app stands with the repository.
            known: What the instance knows of its apps, by client ID.

        Returns:
            The app installed on it; else the one paused there; else the owner's, to install or,
            when it is lost, to replace.

        Raises:
            GitHubUnavailableError: None reads it as far as GitHub said, and it could not say so
                of one that may.
        """
        for place in found:
            if place.app is not None and place.standing is AppStanding.INSTALLED:
                return GitHubAppMatch(app=place.app, installed=True)
        silent = [
            place
            for place in found
            if (app := known.get(place.client_id)) is not None
            and place.app is None
            and (app.owner is None or app.belongs_to(owner))
        ]
        if any(place.unknown for place in silent):
            raise GitHubUnavailableError
        for place in found:
            if place.app is not None and place.standing is AppStanding.SUSPENDED:
                return GitHubAppMatch(app=place.app, suspended=True, page=place.page)
        for place in found:
            if place.app is not None and place.app.belongs_to(owner):
                return GitHubAppMatch(app=place.app)
        for place in silent:
            return GitHubAppMatch(lost=known[place.client_id], deleted=place.deleted)
        if any(place.unknown for place in found):
            raise GitHubUnavailableError
        return GitHubAppMatch()
