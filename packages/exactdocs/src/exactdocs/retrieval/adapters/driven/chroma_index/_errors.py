"""Saying why Chroma did not answer, without the token."""

from chromadb.errors import ChromaError

from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_REASON_CHARS,
)


def failure_reason(error: BaseException, secret: str | None) -> str:
    """Say briefly why Chroma did not answer, never with the token.

    Args:
        error: What the client raised.
        secret: The token, cut out of the message should a server echo it.

    Returns:
        Chroma's error name and message, or the transport error's type, shortened.
    """
    if isinstance(error, ChromaError):
        text = f"{error.name()}: {error.message()}"
    elif isinstance(error, (OSError, ConnectionError)) or type(error).__module__.startswith(
        "httpx"
    ):
        text = type(error).__name__
    else:  # what the client raises for a non-Chroma reply (a proxy's 401 page) or no answer
        text = f"{type(error).__name__}: {error}"
    if secret:
        text = text.replace(secret, "***")
    text = " ".join(text.split())
    return text if len(text) <= CHROMA_REASON_CHARS else f"{text[: CHROMA_REASON_CHARS - 1]}…"
