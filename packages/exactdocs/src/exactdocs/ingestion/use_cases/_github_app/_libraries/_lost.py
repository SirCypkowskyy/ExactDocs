"""Find the libraries that no GitHub App reads any more."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp
from exactdocs.ingestion.use_cases._github_app._libraries._owners import RepositoryOwners


@dataclass(frozen=True, slots=True, kw_only=True)
class LostLibraries:
    """The libraries read with an app that is not connected any more, and no other can take over.

    Only what the instance has stored is looked at. An app deleted on GitHub, or uninstalled there,
    is found by the next sync, which fails.
    """

    github_app: GitHubApp
    """The instance's GitHub Apps."""
    vault: CredentialVault
    """Knows which libraries are read with them."""
    owners: RepositoryOwners
    """Knows whose repositories those are."""

    async def ids(self) -> frozenset[str]:
        """Name them.

        Returns:
            Their IDs, case-folded.
        """
        read_by_apps = await self.vault.read_by_apps()
        if not read_by_apps:
            return frozenset()
        apps = await self.github_app.describe()
        orphans = [read for read in read_by_apps if not any(read.is_read_with(app) for app in apps)]
        owners = await self.owners.of([read.library for read in orphans])
        return frozenset(
            library
            for read in orphans
            if (library := read.library.casefold())
            and not any(read.may_be_read_with(app, owners.get(library)) for app in apps)
        )
