"""Check the credential a client sent before it is offered to a git host."""

from exactdocs.ingestion.dtos import CredentialIn, GitHubAppIn
from exactdocs.ingestion.kinds import CredentialKind
from exactdocs.ingestion.models import (
    AccessToken,
    Credential,
    DeployKey,
    GitHubAppAccess,
    RepositoryUrl,
    check_credential_fits,
)
from exactdocs.ingestion.ports.driven import GitHubApp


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


def kind_of(credential: Credential) -> CredentialKind:
    """Name what a repository is read with, for people.

    Args:
        credential: The library's credential.

    Returns:
        Its kind.
    """
    match credential:
        case AccessToken():
            return CredentialKind.TOKEN
        case DeployKey():
            return CredentialKind.SSH_KEY
        case GitHubAppAccess():
            return CredentialKind.GITHUB_APP
