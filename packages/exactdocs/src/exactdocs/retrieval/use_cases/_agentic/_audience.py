"""The audience a caller's cached answers are kept under."""

import hashlib
import hmac


def caller_audience(caller: str | None, *, key: bytes) -> str:
    """Name the caller whose answers a ``scope = "caller"`` cache keeps apart.

    Args:
        caller: The account searching; ``None`` for a stdio MCP process.
        key: The instance's agentic cache key.

    Returns:
        An HMAC-SHA256 (hex) of the account, never its name.
    """
    return hmac.new(key, f"caller:{caller or ''}".encode(), hashlib.sha256).hexdigest()
