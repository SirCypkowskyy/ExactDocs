"""Validate server addresses and restrict cleartext credentials to loopback."""

import ipaddress
from urllib.parse import urlsplit

from exactdocs.bootstrap.cli.client._error import ClientError
from exactdocs.bootstrap.network.constants import DEFAULT_PORTS


def normalize_url(url: str) -> str:
    """Return the canonical form of a server URL, or raise ``ClientError`` if it is not one.

    Scheme and host are lowercased, the host is IDNA-encoded, a default port and a trailing slash
    are dropped, so two spellings of one server compare equal (a stored token is matched by URL).
    Plain ``http`` is accepted for loopback only: the token and the password would cross the
    network in the clear otherwise.

    Args:
        url: The URL as the user typed it.

    Returns:
        The canonical URL.

    Raises:
        ClientError: It is not an http(s) URL with a host, it holds credentials, a query or a
            fragment, its host or port is malformed, or it is plain http to another machine.
    """
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        message = (
            f"{url!r} is not a server URL; use http(s)://host[:port], e.g. https://docs.example.com"
        )
        raise ClientError(message)
    if parts.username or parts.password or parts.query or parts.fragment:
        message = "the server URL must not hold credentials, a query or a fragment"
        raise ClientError(message)
    scheme = parts.scheme.lower()
    try:
        host = parts.hostname.encode("idna").decode("ascii")
        port = parts.port
    except UnicodeError, ValueError:
        message = f"{url!r} is not a server URL (bad host or port)"
        raise ClientError(message) from None
    if scheme == "http" and not _is_loopback(host):
        message = (
            f"refusing to send credentials over plain http to {host}; "
            "use an https:// URL (plain http is only allowed for localhost)"
        )
        raise ClientError(message)
    if ":" in host:
        host = f"[{host}]"
    if port is not None and port != DEFAULT_PORTS[scheme]:
        host = f"{host}:{port}"
    return f"{scheme}://{host}{parts.path.rstrip('/')}"


def is_loopback_url(url: str) -> bool:
    """Whether a (normalized) URL points at this machine.

    Args:
        url: The URL.

    Returns:
        ``True`` for ``localhost`` or a loopback address.
    """
    return _is_loopback(urlsplit(url).hostname or "")


def _is_loopback(host: str) -> bool:
    """Whether a host name is this machine.

    Args:
        host: The host name or IP address.

    Returns:
        ``True`` for ``localhost`` or a loopback address.
    """
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
