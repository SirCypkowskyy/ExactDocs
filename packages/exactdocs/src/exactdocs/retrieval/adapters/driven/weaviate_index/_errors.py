"""Why Weaviate did not answer, and closing a client that may be dead."""

from collections.abc import Awaitable
from contextlib import suppress

from weaviate.exceptions import (
    UnexpectedStatusCodeError,
    WeaviateBaseError,
    WeaviateGRPCUnavailableError,
)


def reason_for(error: BaseException) -> str:
    """Say briefly why Weaviate did not answer, never with a credential or a response body.

    Args:
        error: What the client raised.

    Returns:
        The HTTP status, or the type of the error.
    """
    if isinstance(error, UnexpectedStatusCodeError):
        return f"HTTP {error.status_code}"
    if isinstance(error, WeaviateGRPCUnavailableError):
        return "its gRPC API does not answer (check grpc_url)"
    if isinstance(error, TimeoutError):
        return "timed out"
    return type(error).__name__


async def quietly(call: Awaitable[object]) -> None:
    """Await a client's ``close()``, ignoring what a dead connection raises then.

    Args:
        call: The call.
    """
    with suppress(WeaviateBaseError, OSError):
        await call
