"""Check the credential a client sent before it is offered to a git host."""

from exactdocs.ingestion.dtos import CredentialIn, GitHubAppIn
from exactdocs.ingestion.models import Credential, RepositoryUrl, check_credential_fits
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
