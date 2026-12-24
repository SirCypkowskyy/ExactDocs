"""Why Qdrant did not answer."""

from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse


def reason_for(error: Exception) -> str:
    """Say briefly why Qdrant did not answer, never with a credential or a response body.

    Args:
        error: What the client raised.

    Returns:
        The HTTP status, or the type of the transport error.
    """
    if isinstance(error, UnexpectedResponse):
        return f"HTTP {error.status_code} {error.reason_phrase}".strip()
    if isinstance(error, ResponseHandlingException):
        return type(error.source).__name__
    return type(error).__name__
