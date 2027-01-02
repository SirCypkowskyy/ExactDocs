"""Which libraries each of the instance's GitHub Apps is said to read, on its own GitHub."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from exactdocs.ingestion.models import (
    AppInstallation,
    AppLibrary,
    AppRepository,
    GitHubAppAccess,
    GitHubAppProfile,
    GitHubAppReach,
    KnownLibrary,
    RepositoryUrl,
    is_on_github,
)
from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp, KnownLibraries
from exactdocs.ingestion.use_cases import ListAppRepositoriesUseCase, ListGitHubAppsUseCase
from exactdocs.ingestion.use_cases._github_app._libraries._ids import RepositoryIds
from exactdocs.ingestion.use_cases._github_app._libraries._owners import RepositoryOwners

HERE, THERE = "https://git.example.com", "https://git.example.com:8443"


@dataclass(frozen=True)
class Instance:
    """Its apps, and the libraries that were read with one that is gone."""

    apps: Sequence[GitHubAppProfile]
    libraries: Sequence[AppLibrary]

    async def describe(self) -> Sequence[GitHubAppProfile]:
        return self.apps

    async def read_by_apps(self) -> Sequence[AppLibrary]:
        return self.libraries

    async def reach(self, client_id: str) -> GitHubAppReach:
        here = AppRepository(repository_id=1, name="acme/docs", private=True)
        one = AppInstallation(
            account="acme", page="", every_repository=True, suspended=False, repositories=(here,)
        )
        [app] = [app for app in self.apps if app.client_id == client_id]
        return GitHubAppReach(base_url=app.base_url, install_page="", installations=(one,))

    async def all(self) -> Sequence[KnownLibrary]:
        return [
            KnownLibrary(library_id=read.library, source_url=f"{read.scope}/acme/docs")
            for read in self.libraries
        ]

    async def of(self, libraries: Collection[str]) -> Mapping[str, str]:
        return {library.casefold(): "acme" for library in libraries}


async def test_a_library_counts_only_for_apps_that_may_read_it_on_its_own_github() -> None:
    gone = GitHubAppAccess(client_id="gone", installation_id=7, repository_id=1)
    instance = Instance(
        apps=[
            GitHubAppProfile(base_url=HERE, client_id="owner-here", owner="Acme"),
            GitHubAppProfile(base_url=THERE, client_id="owner-there", owner="acme"),
            GitHubAppProfile(base_url=THERE, client_id="configured-there", configured=True),
            GitHubAppProfile(base_url=HERE, client_id="configured-here", configured=True),
            GitHubAppProfile(base_url=HERE, client_id="locked", owner="acme", readable=False),
        ],
        libraries=[AppLibrary(library="/acme/docs", scope=HERE, access=gone)],
    )
    listed = await ListGitHubAppsUseCase(
        github_app=cast("GitHubApp", instance),
        vault=cast("CredentialVault", instance),
        owners=cast("RepositoryOwners", instance),
    )()
    assert [app.client_id for app in listed.apps if app.libraries] == [
        "owner-here",
        "configured-here",
    ]


async def test_a_repository_is_no_library_of_another_server_on_the_same_host() -> None:
    gone = GitHubAppAccess(client_id="gone", installation_id=7, repository_id=1)
    instance = Instance(
        apps=[
            GitHubAppProfile(base_url=HERE, client_id="here"),
            GitHubAppProfile(base_url=THERE, client_id="there"),
        ],
        libraries=[AppLibrary(library="/acme/docs", scope=HERE, access=gone)],
    )
    repositories = ListAppRepositoriesUseCase(
        github_app=cast("GitHubApp", instance),
        vault=cast("CredentialVault", instance),
        known=cast("KnownLibraries", instance),
    )
    found = {
        name: (await repositories(name)).installations[0].repositories[0].library
        for name in ("here", "there")
    }
    assert found == {"here": "/acme/docs", "there": None}


def test_an_ssh_address_is_on_the_github_of_its_host() -> None:
    assert is_on_github("ssh://git.example.com:2222", THERE)
    assert is_on_github(THERE, "ssh://git.example.com:2222")
    assert not is_on_github("ssh://github.com", THERE)


async def test_an_id_is_that_of_the_server_the_address_is_on() -> None:
    gone = GitHubAppAccess(client_id="gone", installation_id=7, repository_id=42)
    library = AppLibrary(library="/acme/docs", scope=HERE, access=gone)
    ids = RepositoryIds(vault=cast("CredentialVault", Instance(apps=[], libraries=[library])))
    found = {
        host: await ids.of("/Acme/docs", RepositoryUrl.parse(f"{host}/acme/docs"))
        for host in (HERE, THERE, "ssh://git@git.example.com:2222")
    }
    assert found == {HERE: 42, THERE: None, "ssh://git@git.example.com:2222": 42}
