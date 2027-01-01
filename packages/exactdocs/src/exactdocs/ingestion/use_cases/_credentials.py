"""Check the credential a client sent before it is offered to a git host."""

from exactdocs.ingestion.dtos import CredentialIn, GitHubAppIn
from exactdocs.ingestion.errors import CredentialsRequiredError
from exactdocs.ingestion.models import (
    Credential,
    GitHubAppAccess,
    RepositoryUrl,
    check_credential_fits,
)
from exactdocs.ingestion.ports.driven import CredentialVault, GitHubApp


async def checked_credential(
    sent: CredentialIn | None, repository: RepositoryUrl, github_app: GitHubApp
) -> Credential | None:
    """Convert what a client sent and refuse one the repository cannot be read with.

    Args:
        sent: The credential a client sent, if any.
        repository: The repository it is for.
        github_app: The instance's GitHub App, asked when the client chose it.

    Returns:
        The credential, or None when none was sent.
    """
    if sent is None:
        return None
    if isinstance(sent, GitHubAppIn):
        return await github_app.connect(repository)
    credential = sent.to_model()
    check_credential_fits(repository, credential)
    return credential


async def replacement_credential(
    sent: CredentialIn | None,
    library: str,
    repository: RepositoryUrl,
    *,
    vault: CredentialVault,
    github_app: GitHubApp,
) -> Credential | None:
    """Check a credential sent for a library that exists.

    One that is read with a GitHub App stays bound to its repository when the app is sent again:
    another repository may have the address by now.

    Args:
        sent: The credential a client sent, if any.
        library: The library ID.
        repository: Where the library comes from.
        vault: Where its credential is kept.
        github_app: The instance's GitHub App.

    Returns:
        The credential, or None when none was sent.
    """
    if not isinstance(sent, GitHubAppIn):
        return await checked_credential(sent, repository, github_app)
    try:
        stored = await vault.load(library, repository.credential_scope)
    except CredentialsRequiredError:  # what it was bound to cannot be read any more
        stored = None
    bound_to = stored.repository_id if isinstance(stored, GitHubAppAccess) else None
    return await github_app.connect(repository, bound_to)
