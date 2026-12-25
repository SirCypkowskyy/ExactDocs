"""Which issuer and endpoint URLs may be used."""

import ipaddress
from urllib.parse import urlsplit


def secure_url(url: str) -> bool:
    """Whether an issuer or endpoint URL may be used: HTTPS, or HTTP on a loopback host.

    Args:
        url: The URL.

    Returns:
        ``True`` for ``https://...``, and for ``http://`` to ``localhost`` or a loopback IP
        (development only).
    """
    parts = urlsplit(url)
    if not parts.hostname:
        return False
    if parts.scheme == "https":
        return True
    if parts.scheme != "http":
        return False
    if parts.hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(parts.hostname).is_loopback
    except ValueError:
        return False
