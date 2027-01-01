"""How many libraries each of the instance's GitHub Apps is said to read."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from exactdocs.ingestion.models import AppLibrary, GitHubAppAccess, GitHubAppProfile
from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp
from exactdocs.ingestion.use_cases import ListGitHubAppsUseCase
from exactdocs.ingestion.use_cases._github_app._libraries._owners import RepositoryOwners

HERE, THERE = "https://github.com", "https://git.example.com"


@dataclass(frozen=True)
class Instance:
    """Its apps, and the libraries that were read with one that is gone."""

    apps: Sequence[GitHubAppProfile]
    libraries: Sequence[AppLibrary]

    async def describe(self) -> Sequence[GitHubAppProfile]:
        return self.apps

    async def read_by_apps(self) -> Sequence[AppLibrary]:
        return self.libraries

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
