"""Map client and HTTP errors to CLI exit codes."""

from exactdocs.bootstrap.cli.client import (
    ApiError,
    ClientError,
)
from exactdocs.bootstrap.cli.constants import (
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_FAILED,
    EXIT_IMPORT,
    EXIT_NOT_FOUND,
    EXIT_USAGE,
)
from exactdocs.bootstrap.cli.library._errors.import_failed import ImportFailedError
from exactdocs.bootstrap.cli.library._errors.usage import UsageError


def exit_code(error: ClientError) -> int:
    """Map a failure to the process exit status.

    Args:
        error: The failure.

    Returns:
        The exit status (``EXIT_*``): by kind, and for an API error by its HTTP status.
    """
    if isinstance(error, ImportFailedError):
        return EXIT_IMPORT
    if isinstance(error, UsageError):
        return EXIT_USAGE
    if isinstance(error, ApiError):
        by_status = {
            401: EXIT_AUTH,
            403: EXIT_AUTH,
            404: EXIT_NOT_FOUND,
            409: EXIT_CONFLICT,
            400: EXIT_USAGE,
            422: EXIT_USAGE,
        }
        return by_status.get(error.status, EXIT_FAILED)
    return EXIT_FAILED
