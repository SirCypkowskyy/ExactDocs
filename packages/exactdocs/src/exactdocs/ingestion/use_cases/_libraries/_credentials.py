"""Store the credential sent with a new library."""

from exactdocs.ingestion.models import Credential
from exactdocs.ingestion.ports.driven import AccessPolicy, CredentialVault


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
