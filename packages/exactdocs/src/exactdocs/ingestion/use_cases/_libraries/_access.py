"""Read what the caller may do with a library."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import GetLibraryAccessQuery, LibraryAccess
from exactdocs.ingestion.errors import CredentialsRequiredError, UnknownLibraryError
from exactdocs.ingestion.models import Access, ProposedId
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    LibraryIds,
    LibrarySources,
)
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._credentials import kind_of


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLibraryAccessUseCase:
    """Implements ``ports.driving.GetLibraryAccess``."""

    vault: CredentialVault
    """Where credentials are kept."""
    sources: LibrarySources
    """Where a library's articles come from: a credential opens for its repository's host only."""
    library_ids: LibraryIds
    """Tells which libraries exist."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetLibraryAccessQuery) -> LibraryAccess:
        """Report a library with a stored credential as private; ``UnknownLibraryError`` if none.

        Fails closed: a public repository that was given a token anyway counts as private, so its
        images are never linked to the host. Library IDs are lower-case.

        Args:
            query: The library.

        Returns:
            Whether it is private, and what it is read with.

        Raises:
            UnknownLibraryError: No library has that ID.
        """
        await require_role(self.access, query.library, Access.READ)
        library = query.library.lower()
        if not await self.library_ids.is_taken(ProposedId(library)):
            raise UnknownLibraryError(query.library)
        if not await self.vault.has(library):
            return LibraryAccess(private=False, credential=None)
        source = await self.sources.get(library)
        try:
            credential = await self.vault.load(library, source.url.credential_scope)
        except CredentialsRequiredError:
            credential = None
        kind = kind_of(credential) if credential is not None else None
        return LibraryAccess(private=True, credential=kind)
