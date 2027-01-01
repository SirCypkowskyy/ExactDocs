"""Read a library's repository with another credential from now on."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import LibraryAccess, ReplaceCredentialCommand
from exactdocs.ingestion.errors import UnknownLibraryError
from exactdocs.ingestion.models import Access, Credential, RepositoryUrl, kind_of
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitHubApp,
    GitRemote,
    LibrarySources,
)
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._credentials import replacement_credential
from exactdocs_kernel import NotFoundError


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
            await self._store(library, source.url, credential)
        kind = kind_of(credential) if credential is not None else None
        return LibraryAccess(private=True, credential=kind)

    async def _store(self, library: str, tried: RepositoryUrl, credential: Credential) -> None:
        """Store the credential, unless the library was removed while it was tried.

        A removal takes the library away first and its credential after that, so one saved too
        late is found by looking for the library again.

        Args:
            library: The library ID.
            tried: The repository the credential reads.
            credential: The credential.

        Raises:
            UnknownLibraryError: The library is one of another repository by now.
            NotFoundError: The library is gone.
        """
        if (await self.sources.get(library)).url != tried:
            raise UnknownLibraryError(library)
        await self.access.set_private(library, private=True)
        await self.vault.save(library, tried.credential_scope, credential)
        try:
            await self.sources.get(library)
        except NotFoundError:
            await self.vault.delete(library)
            raise
