"""Check a repository before it is added."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import CheckedRepository, CheckRepositoryCommand
from exactdocs.ingestion.errors import LibraryIdTakenError
from exactdocs.ingestion.models import RepositoryUrl
from exactdocs.ingestion.ports.driven import (
    GitHubApp,
    GitRemote,
    LibraryIds,
)
from exactdocs.ingestion.use_cases._credentials import checked_credential


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRepositoryUseCase:
    """Implements ``ports.driving.CheckRepository``."""

    remote: GitRemote
    """Lists a repository's refs."""
    library_ids: LibraryIds
    """Tells which library IDs are taken."""
    github_app: GitHubApp
    """Reads repositories when the client chose the instance's GitHub App."""

    async def __call__(self, command: CheckRepositoryCommand) -> CheckedRepository:
        """Parse the URL, refuse a taken ID, then ask the remote for its default branch.

        Args:
            command: The URL and, optionally, a credential.

        Returns:
            The host, the proposed library ID, the default branch and the SSH host key.

        Raises:
            LibraryIdTakenError: A library already has the ID the URL proposes.
        """
        repository = RepositoryUrl.parse(command.url)
        if await self.library_ids.is_taken(repository.library_id):
            raise LibraryIdTakenError(repository.library_id)
        credential = await checked_credential(command.credential, repository, self.github_app)
        refs = await self.remote.list_refs(repository, "HEAD", credential=credential)
        return CheckedRepository(
            host=repository.host_kind,
            library_id=repository.library_id,
            default_branch=refs.default_branch,
            host_key_fingerprint=await self.remote.host_key_fingerprint(repository),
        )
