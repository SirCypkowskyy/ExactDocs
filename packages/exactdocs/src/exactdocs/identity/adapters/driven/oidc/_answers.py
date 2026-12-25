"""Read the fields of an issuer's JSON answers and claims."""

from collections.abc import Mapping
from typing import Any


def claim(claims: Mapping[str, Any], path: str) -> object:
    """Return the claim at a dotted path (``realm_access.roles``), or ``None``.

    A claim whose own name holds a dot (``https://example.com/groups``) is found as it is first.

    Args:
        claims: The claims.
        path: The claim's name, or a dotted path through nested objects.

    Returns:
        The value, or ``None`` when it is missing.
    """
    if path in claims:
        return claims[path]
    value: object = claims
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return None
        value = value[part]
    return value


def text(body: Mapping[str, Any], name: str) -> str | None:
    """Return a non-empty text field of a JSON object, or ``None``.

    Args:
        body: The object.
        name: The field.

    Returns:
        The text, or ``None``.
    """
    value = body.get(name)
    return value if isinstance(value, str) and value else None


def error_code(body: Mapping[str, Any]) -> str:
    """Return the OAuth error code of a refused request, for the log (never its description).

    Args:
        body: The error response.

    Returns:
        The ``error`` code, or ``unknown``; at most 64 characters.
    """
    error = body.get("error")
    return error[:64] if isinstance(error, str) else "unknown"
