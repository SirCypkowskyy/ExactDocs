"""The credential a client sent, refused when the repository's transport cannot carry it."""

from exactdocs.ingestion.dtos import CredentialIn
from exactdocs.ingestion.models import Credential, RepositoryUrl, check_credential_fits


def checked_credential(sent: CredentialIn | None, repository: RepositoryUrl) -> Credential | None:
    """Convert what a client sent and refuse one the repository's transport cannot carry.

    Args:
        sent: The credential a client sent, if any.
        repository: The repository it is for.

    Returns:
        The credential, or None when none was sent.
    """
    if sent is None:
        return None
    credential = sent.to_model()
    check_credential_fits(repository, credential)
    return credential
