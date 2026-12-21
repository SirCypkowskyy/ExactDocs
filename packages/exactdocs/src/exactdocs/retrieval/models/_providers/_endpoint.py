"""Checks of what a provider profile sends with every call: its URLs and its extra headers."""

from urllib.parse import urlsplit

from exactdocs.retrieval.constants._ai import (
    CREDENTIAL_HEADER_SUFFIXES,
    CREDENTIAL_HEADERS,
    HEADER_NAME,
    MAX_HEADER_VALUE,
    MAX_HEADERS,
)
from exactdocs.retrieval.errors import InvalidProviderError


def check_headers(name: str, headers: tuple[tuple[str, str], ...]) -> None:
    """At most ``MAX_HEADERS`` extra headers, token names, one-line values, no credentials.

    A header that carries a credential would sit unsealed in the database and the file:
    the key belongs in the key field, which is sealed (or read from a file).

    Args:
        name: The profile, for the error message.
        headers: Its extra headers, as names and values.

    Raises:
        InvalidProviderError: A header breaks one of these rules.
    """
    if len(headers) > MAX_HEADERS:
        raise InvalidProviderError(name, f"at most {MAX_HEADERS} headers")
    for header, value in headers:
        if not HEADER_NAME.fullmatch(header):
            raise InvalidProviderError(name, "a header name must be an HTTP token")
        lowered = header.lower()
        if lowered in CREDENTIAL_HEADERS or lowered.endswith(CREDENTIAL_HEADER_SUFFIXES):
            raise InvalidProviderError(
                name,
                f"header {header} carries a credential: use the key field (api_key, "
                "api_key_file), which is sealed",
            )
        if len(value) > MAX_HEADER_VALUE or any(c in value for c in "\r\n\0"):
            reason = f"the value of header {header} is too long or holds a line break"
            raise InvalidProviderError(name, reason)


def is_url(text: str, schemes: set[str]) -> bool:
    """Tell whether ``text`` is an absolute URL with a host in one of ``schemes``.

    Args:
        text: The URL.
        schemes: The schemes allowed.

    Returns:
        True when it is.
    """
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    return parts.scheme in schemes and bool(parts.hostname) and not any(c.isspace() for c in text)
