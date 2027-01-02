"""Store the credential sent with a new library, or for one that exists."""

from exactdocs.ingestion.errors import UnknownLibraryError
from exactdocs.ingestion.models import Credential, RepositoryUrl
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    LibraryLocks,
    LibrarySources,
)


async def store_credential(
    vault: CredentialVault,
    access: AccessPolicy,
    library: str,
    scope: str,
    credential: Credential | None,
) -> None:
    """Store a new library's credential, or forget one an earlier library of its ID left.

    Identity hears that the library is private before the credential lands, so no role rule
    for every library reaches it meanwhile.

    Args:
        vault: Where credentials are kept.
        access: Library roles, told whether the library is private.
        library: The library ID.
        scope: Where the credential may be offered.
        credential: The token or deploy key; ``None`` for a public repository.
    """
    if credential is None:
        await vault.delete(library)
        await access.set_private(library, private=False)
        return
    await access.set_private(library, private=True)
    await vault.save(library, scope, credential)


async def store_replacement(
    library: str,
    tried: RepositoryUrl,
    credential: Credential,
    *,
    vault: CredentialVault,
    access: AccessPolicy,
    sources: LibrarySources,
    locks: LibraryLocks,
) -> None:
    """Store a credential that was just tried for a library that exists.

    The library may have been removed meanwhile, or made anew from another repository: it is looked
    for again under the lock a removal takes. Raises ``NotFoundError`` when it is gone.

    Args:
        library: The library ID.
        tried: The repository the credential reads.
        credential: The credential.
        vault: Where credentials are kept.
        access: Library roles, told that the library is private.
        sources: Where a library's articles come from.
        locks: Shared with the removal of a library.

    Raises:
        UnknownLibraryError: The library is one of another repository by now.
    """
    async with locks.of(library):
        if (await sources.get(library)).url != tried:
            raise UnknownLibraryError(library)
        await access.set_private(library, private=True)
        await vault.save(library, tried.credential_scope, credential)
