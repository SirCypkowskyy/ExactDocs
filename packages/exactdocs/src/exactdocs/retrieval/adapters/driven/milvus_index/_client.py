"""What the client leaves to its caller: the reason of a failure, and stopping Milvus Lite."""

from pymilvus import MilvusException


def reason_for(error: BaseException) -> str:
    """Say briefly why Milvus did not answer, never with a credential.

    Args:
        error: What the client raised.

    Returns:
        Milvus' error code and message, or the type of the error.
    """
    if isinstance(error, MilvusException):
        return f"{type(error).__name__} {error.code}: {error.message}"[:200]
    return type(error).__name__


def release_lite(uri: str) -> None:
    """Stop Milvus Lite's engine for a ``.db`` directory, if this process runs one.

    Args:
        uri: The directory, as the backend names it.
    """
    try:
        from milvus_lite.server_manager import server_manager_instance  # ruff: ignore[import-outside-top-level] -- optional extra
    except ImportError:
        return
    server_manager_instance.release_server(uri)
