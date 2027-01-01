"""List the repositories one of the instance's GitHub Apps reads."""

from collections.abc import Collection
from dataclasses import dataclass
from urllib.parse import urlsplit

from exactdocs.ingestion.dtos import AppInstallationsOut, AppRepositoriesOut, AppRepositoryOut
from exactdocs.ingestion.models import RepositoryUrl
from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp, KnownLibraries


@dataclass(frozen=True, slots=True, kw_only=True)
class ListAppRepositoriesUseCase:
    """Implements ``ports.driving.ListAppRepositories``."""

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    vault: CredentialVault
    """Knows which libraries are read with them."""
    known: KnownLibraries
    """Knows the libraries read without them, as public ones are."""

    async def __call__(self, client_id: str) -> AppRepositoriesOut:
        """Ask GitHub, and say which of the repositories are libraries already.

        A library that an app reads, whichever it is, is found by GitHub's ID of its repository, so
        a renamed one is found too, and another repository that took its old name is not taken for
        it. Any other library is found by its address.

        Args:
            client_id: The app's client ID.

        Returns:
            Where it is installed, and what it reads there.
        """
        reach = await self.github_app.reach(client_id)
        host = urlsplit(reach.base_url).hostname
        libraries = {
            read.access.repository_id: read.library
            for read in await self.vault.read_by_apps()
            if urlsplit(read.scope).hostname == host
        }
        by_address = await self._by_address(
            host, {bound.casefold() for bound in libraries.values()}
        )
        return AppRepositoriesOut(
            install_page=reach.install_page,
            installations=[
                AppInstallationsOut(
                    account=installation.account,
                    page=installation.page,
                    every_repository=installation.every_repository,
                    suspended=installation.suspended,
                    total=installation.total,
                    repositories=[
                        AppRepositoryOut(
                            name=repository.name,
                            url=f"{reach.base_url}/{repository.name}",
                            private=repository.private,
                            library=libraries.get(repository.repository_id)
                            or by_address.get(repository.name.lower()),
                        )
                        for repository in installation.repositories
                    ],
                )
                for installation in reach.installations
            ],
        )

    async def _by_address(self, host: str | None, bound: Collection[str]) -> dict[str, str]:
        """Find the libraries of a GitHub by where they come from.

        Args:
            host: The GitHub's host name.
            bound: The libraries to leave out, case-folded: they are found by GitHub's ID.

        Returns:
            Each library's ID, by the lower-case ``owner/name`` of its repository.
        """
        urls = [
            (RepositoryUrl.parse(library.source_url), library.library_id)
            for library in await self.known.all()
        ]
        return {
            "/".join(url.owner_and_name).lower(): library
            for url, library in urls
            if url.hostname == host and library.casefold() not in bound
        }
