"""``ConnectedGitHubApps``: the instance's apps, and which of them reads a repository."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Never

from exactdocs.ingestion.adapters.driven.github_app._answers import worst
from exactdocs.ingestion.adapters.driven.github_app._instance._placed import Placed
from exactdocs.ingestion.adapters.driven.github_app._instance._reach import ask_reach
from exactdocs.ingestion.adapters.driven.github_app._opener import GitHubAppOpener
from exactdocs.ingestion.adapters.driven.github_app._reader import GitHubAppReader
from exactdocs.ingestion.errors import (
    CredentialProblem,
    GitHubAppGoneError,
    GitHubAppNoAccessError,
    GitHubAppNotConfiguredError,
    GitHubAppRefusedError,
    GitHubAppSuspendedError,
    GitHubAppUnreadableError,
    GitHubUnavailableError,
    InvalidCredentialError,
)
from exactdocs.ingestion.models import (
    GitHubAppAccess,
    GitHubAppMatch,
    GitHubAppProfile,
    GitHubAppReach,
    GitHubAppRegistration,
    IssuedAccess,
    RepositoryUrl,
)
from exactdocs.ingestion.ports.driven import AppTakeovers, GitHubAppStore


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectedGitHubApps:
    """Implements ``ports.driven.GitHubApp`` for the configured app and the stored ones.

    The store is read on every use, so an app connected or removed through one server process
    counts at once in all of them.
    """

    store: GitHubAppStore
    """Where the apps connected in the web UI are kept."""
    takeovers: AppTakeovers
    """Told when a library is read with another app than the one it stores."""
    opener: GitHubAppOpener
    """Builds their readers."""
    configured: GitHubAppReader | None = None
    """The app of the server's configuration; a stored one with its client ID is ignored."""
    _open: dict[GitHubAppRegistration, GitHubAppReader] = field(
        default_factory=dict, init=False, repr=False
    )
    """The readers of the apps stored now, with the tokens they keep."""
    _reading: dict[GitHubAppAccess, str] = field(default_factory=dict, init=False, repr=False)
    """The client ID of the app that read a library last, when another one connected it."""

    async def describe(self) -> Sequence[GitHubAppProfile]:
        """Say which apps there are.

        Returns:
            The apps, without their keys, the configured one first.
        """
        stored = await self.store.load()
        first = () if self.configured is None else (self.configured.configured(),)
        taken = {app.client_id for app in first}
        apps = [app.profile for app in stored.apps if app.client_id not in taken]
        sealed = [
            GitHubAppProfile(base_url="", client_id=client_id, readable=False)
            for client_id in stored.unreadable
            if client_id not in taken
        ]
        return [*first, *apps, *sealed]

    async def reach(self, client_id: str) -> GitHubAppReach:
        """Ask GitHub where an app is installed, and which repositories it reads.

        Args:
            client_id: The app's client ID.

        Returns:
            Its installations, and the page where it is installed.

        Raises:
            GitHubAppNotConfiguredError: The instance has no such app.
        """
        for reader in await self._readers():
            if reader.api.client_id == client_id:
                return await ask_reach(reader)
        raise GitHubAppNotConfiguredError

    async def find(
        self, repository: RepositoryUrl, repository_id: int | None = None
    ) -> GitHubAppMatch:
        """Ask GitHub, for every app at once, about a repository.

        Args:
            repository: The repository.
            repository_id: GitHub's ID of it, when it is a library's.

        Returns:
            The app installed on it, else the one of its owner's account; raises
            ``GitHubUnavailableError`` only when an app GitHub said nothing of may be the one.
        """
        try:
            readers = [r for r in await self._readers() if r.reads(repository)]
        except GitHubAppNotConfiguredError:
            return GitHubAppMatch()
        found = await asyncio.gather(
            *(Placed.ask(reader, repository, repository_id) for reader in readers)
        )
        known = {app.client_id: app for app in await self.describe()}
        return Placed.match(repository.owner_and_name[0], found, known)

    async def connect(
        self, repository: RepositoryUrl, repository_id: int | None = None
    ) -> GitHubAppAccess:
        """Find an app installed on a repository, and GitHub's ID of that repository.

        Args:
            repository: The repository.
            repository_id: GitHub's ID of it, when a library is bound to it already.

        Returns:
            What the library stores.

        Raises:
            InvalidCredentialError: Every app is on another host.
            worst: Why no app reads it.
        """
        refusals: list[Exception] = []
        for reader in await self._readers():
            if not reader.reads(repository):
                continue
            try:
                return await reader.connect(repository, repository_id)
            except (
                GitHubUnavailableError,
                GitHubAppNoAccessError,
                GitHubAppGoneError,
                GitHubAppRefusedError,
                GitHubAppSuspendedError,
            ) as refused:
                refusals.append(refused)
        if not refusals:
            raise InvalidCredentialError(CredentialProblem.APP_HOST)
        raise worst(refusals)

    async def issue(
        self, repository: RepositoryUrl, access: GitHubAppAccess, *, fresh: bool = False
    ) -> IssuedAccess:
        """Return a token that reads this one repository.

        The app that connected the library is asked first, then the others: one of them may have
        taken its place. That one is stored, unless GitHub just did not answer for the first.

        Args:
            repository: The library's repository.
            access: What ``connect`` returned.
            fresh: Ask GitHub now, also when a token is kept.

        Returns:
            The token, and the repository's address now.

        Raises:
            worst: Why no app reads it.
        """
        refusals: list[Exception] = []
        readers = await self._readers(first=self._reading.get(access, access.client_id))
        working = {reader.api.client_id for reader in readers}
        for reader in readers:
            try:
                issued = await reader.issue(repository, access, fresh=fresh)
            except (
                GitHubUnavailableError,
                GitHubAppNoAccessError,
                GitHubAppGoneError,
                GitHubAppRefusedError,
                GitHubAppSuspendedError,
            ) as refused:
                refusals.append(refused)
                if not isinstance(refused, GitHubUnavailableError):
                    working.discard(reader.api.client_id)
            else:
                self._reading[access] = reader.api.client_id
                if access.client_id not in working:
                    await self.takeovers.take_over(access, reader.api.client_id)
                return issued
        raise worst(refusals)

    async def confirm(self, issued: IssuedAccess, access: GitHubAppAccess) -> bool:
        """Ask the GitHub that issued the token which repository is at the address git just read.

        Args:
            issued: What git read with.
            access: What ``connect`` returned.

        Returns:
            True for the library's own; False also when the app was removed during the read: no
            other app's GitHub is sent its token.
        """
        for reader in await self._readers():
            if reader.api.client_id == issued.client_id and reader.reads(issued.repository):
                return await reader.confirm(issued, access)
        return False

    async def _readers(self, *, first: str | None = None) -> list[GitHubAppReader]:
        """Read the store and return the readers of every app.

        Args:
            first: The client ID of the app to put first.

        Returns:
            At least one; the same reader as long as an app is the same.
        """
        stored = await self.store.load()
        for forgotten in self._open.keys() - set(stored.apps):
            del self._open[forgotten]
        readers = [] if self.configured is None else [self.configured]
        taken = {reader.api.client_id for reader in readers}
        broken = bool(stored.unreadable)
        for app in stored.apps:
            if app.client_id in taken:
                continue
            try:
                readers.append(self._reader(app))
            except ValueError:
                broken = True
        if not readers:
            self._refuse(broken=broken)
        return sorted(readers, key=lambda reader: reader.api.client_id != first)

    @staticmethod
    def _refuse(*, broken: bool) -> Never:
        """Say why there is no app to read with.

        Args:
            broken: There are apps, and none of their keys opens.

        Raises:
            GitHubAppUnreadableError: They have to be connected again.
            GitHubAppNotConfiguredError: There is no app.
        """
        if broken:
            raise GitHubAppUnreadableError
        raise GitHubAppNotConfiguredError

    def _reader(self, app: GitHubAppRegistration) -> GitHubAppReader:
        """Open an app once.

        Args:
            app: The app.

        Returns:
            Its reader (``ValueError`` for a key that is not one any more).
        """
        reader = self._open.get(app)
        if reader is None:
            reader = self._open[app] = self.opener.open(
                base_url=app.base_url, client_id=app.client_id, key=app.private_key
            )
        return reader
