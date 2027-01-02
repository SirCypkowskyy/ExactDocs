"""Read a library's repository with another credential from now on."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import LibraryAccess, ReplaceCredentialCommand
from exactdocs.ingestion.models import Access, kind_of
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitHubApp,
    GitRemote,
    LibraryLocks,
    LibrarySources,
)
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._credentials import replacement_credential
from exactdocs.ingestion.use_cases._libraries._credentials import store_replacement


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceCredentialUseCase:
    """Implements ``ports.driving.ReplaceCredential``."""

    remote: GitRemote
    """Reads the repository once with the new credential."""
    sources: LibrarySources
    """Where a library's articles come from."""
    vault: CredentialVault
    """Where the credential is kept."""
    github_app: GitHubApp
    """Reads repositories when the client chose the instance's GitHub App."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""
    locks: LibraryLocks
    """Shared with the removal of a library."""

    async def __call__(self, command: ReplaceCredentialCommand) -> LibraryAccess:
        """Try the credential on the repository, then store it in place of the old one.

        A credential that cannot read the repository changes nothing. The library's versions
        are not touched.

        Args:
            command: The library and its new credential.

        Returns:
            The library's access: private.
        """
        library = command.library
        await require_role(self.access, library, Access.ADMINISTER)
        source = await self.sources.get(library)
        credential = await replacement_credential(
            command.credential, library, source.url, vault=self.vault, github_app=self.github_app
        )
        await self.remote.list_refs(source.url, "HEAD", credential=credential)
        if credential is not None:
            await store_replacement(
                library,
                source.url,
                credential,
                vault=self.vault,
                access=self.access,
                sources=self.sources,
                locks=self.locks,
            )
        kind = kind_of(credential) if credential is not None else None
        return LibraryAccess(private=True, credential=kind)
