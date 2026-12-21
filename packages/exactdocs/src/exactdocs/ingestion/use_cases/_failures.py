"""What a failed job or step records: the text users see, its stable code, a login demand read."""

from exactdocs.ingestion.constants import UNEXPECTED_ERROR
from exactdocs.ingestion.errors import (
    CredentialsRequiredError,
    NotAGitRepositoryError,
    RepositoryAuthRequiredError,
    RepositoryUnreachableError,
)
from exactdocs.ingestion.models import Credential, SyncErrorCode
from exactdocs_kernel import DomainError


def describe_failure(error: Exception) -> str:
    """Return the text users see: a domain error says what is wrong, else only its type.

    Args:
        error: Why the job failed.

    Returns:
        The text.
    """
    return str(error) if isinstance(error, DomainError) else f"unexpected {type(error).__name__}"


def failure_code(error: Exception) -> str:
    """Return the stable code a failed job records for ``error``.

    A repository that cannot be read is ``repo_unreachable``, a refused or unreadable credential
    ``auth_failed`` (callers that sent no credential turn an auth demand into
    ``NotAGitRepositoryError`` first, see ``read_failure``); any other domain error keeps its own
    code (``no_articles``, ``host_key_changed``...), anything else is ``unexpected``.

    Args:
        error: Why the job failed.

    Returns:
        The code.
    """
    # Upstream failures, by what users can do about them; the git adapter's finer errors stay the
    # HTTP answer of the request that met them (adding a library), a job records the coarse code.
    match error:
        case NotAGitRepositoryError() | RepositoryUnreachableError():
            return SyncErrorCode.REPO_UNREACHABLE
        case RepositoryAuthRequiredError() | CredentialsRequiredError():
            return SyncErrorCode.AUTH_FAILED
    return error.code if isinstance(error, DomainError) else UNEXPECTED_ERROR


def read_failure(error: DomainError, credential: Credential | None) -> DomainError:
    """Return what ``error`` means for a library read with ``credential``.

    A server that wants a login when none was sent is hiding the repository: it was deleted or
    made private (GitHub answers a missing repository with 401, never 404). Only when a token or
    key was sent and refused is it a credential problem.

    Args:
        error: What reading the repository raised.
        credential: The credential it was read with, if any.

    Returns:
        ``NotAGitRepositoryError`` for a login demand without a credential, else ``error``.
    """
    if credential is None and isinstance(error, RepositoryAuthRequiredError):
        return NotAGitRepositoryError()
    return error
