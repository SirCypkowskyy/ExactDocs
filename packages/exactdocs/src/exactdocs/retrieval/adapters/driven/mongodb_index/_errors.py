"""The client's failures, in words that hold no secret."""

from collections.abc import Collection

from pymongo.errors import (
    ConfigurationError,
    ExecutionTimeout,
    NetworkTimeout,
    OperationFailure,
    ServerSelectionTimeoutError,
)

from exactdocs.retrieval.constants._search_servers import MONGODB_AUTH_FAILED, MONGODB_UNAUTHORIZED


def _short(error: BaseException, hidden: Collection[str]) -> str:
    """Return an error's message on one line, cut at 200 characters, without any secret.

    Args:
        error: The error.
        hidden: The secrets (the password) never to repeat.

    Returns:
        The message.
    """
    text = " ".join(str(error).split())
    for secret in hidden:
        text = text.replace(secret, "***")
    return text[:200]


def failure_reason(error: BaseException, hidden: Collection[str]) -> str:
    """Say briefly why MongoDB did not answer, never with a credential.

    Args:
        error: What the client raised.
        hidden: The secrets never to repeat.

    Returns:
        The kind of failure, with the server's own message for a refused command.
    """
    if isinstance(error, OperationFailure) and error.code == MONGODB_AUTH_FAILED:
        return "authentication failed: check the user and password"
    if isinstance(error, OperationFailure) and error.code == MONGODB_UNAUTHORIZED:
        return f"permission denied ({_short(error, hidden)})"
    if isinstance(error, ServerSelectionTimeoutError):
        return f"no server answered ({_short(error, hidden)})"
    if isinstance(error, ExecutionTimeout | NetworkTimeout):
        return f"timed out ({type(error).__name__})"
    if isinstance(error, ConfigurationError):
        return f"invalid connection string or options ({_short(error, hidden)})"
    return f"{type(error).__name__}: {_short(error, hidden)}"
