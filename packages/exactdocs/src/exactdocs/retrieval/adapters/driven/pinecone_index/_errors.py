"""The client's failures, as the port's error."""

from collections.abc import Generator
from contextlib import contextmanager

from pinecone import PineconeError

from exactdocs.retrieval.errors import IndexBackendUnavailableError


def _reason(error: Exception) -> str:
    """Say why a request failed, without the request (which carries the key in a header).

    Args:
        error: What the client raised.

    Returns:
        A short reason.
    """
    text = " ".join(str(error).split())
    return f"{type(error).__name__}: {text}"[:300] if text else type(error).__name__


@contextmanager
def answering(name: str) -> Generator[None]:
    """Turn the client's failures into ``IndexBackendUnavailableError``.

    Args:
        name: The backend's name.

    Yields:
        Nothing; the block runs inside.

    Raises:
        IndexBackendUnavailableError: Pinecone refused, failed or did not answer.
    """
    try:
        yield
    except (PineconeError, OSError) as error:
        raise IndexBackendUnavailableError(name, _reason(error)) from error
