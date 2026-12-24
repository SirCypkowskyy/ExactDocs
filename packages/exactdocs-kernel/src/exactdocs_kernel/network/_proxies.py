"""Proxy URLs: usable or not, their failures, and their credentials kept out of sight."""

from urllib.parse import unquote, urlsplit

from exactdocs_kernel.constants import (
    _MIN_SECRET,
    _PROXY_AUTH_MARKERS,
    _PROXY_REFUSED_MARKERS,
    _PROXY_SCHEMES,
    _TLS_MARKERS,
    _URL_USERINFO,
    REDACTED,
)


def redact_url(text: str) -> str:
    """Replace the credentials of every URL in a text with ``***``.

    Args:
        text: A URL, or any text that may hold URLs (an error message).

    Returns:
        The text, each ``scheme://user:password@`` shown as ``scheme://***@``.
    """
    return _URL_USERINFO.sub(rf"\g<scheme>{REDACTED}@", text)


def proxy_failure(proxy: str, target: str, detail: str) -> str:
    """Say that a connection through a proxy failed, naming the proxy and the host it was for.

    Args:
        proxy: The proxy URL (its credentials are never shown).
        target: The host (``host`` or ``host:port``) the connection was for.
        detail: What the client reported: a status line, an OS or TLS error. It must hold no
            secret (``OutboundNetwork.redact`` it first).

    Returns:
        The message: credentials the proxy asked for, a TLS failure, or the connection failing.
    """
    shown, detail = redact_url(proxy), redact_url(detail.strip()) or "no answer"
    lowered = detail.lower()
    if any(marker in lowered for marker in _PROXY_AUTH_MARKERS):
        return (
            f"the proxy {shown} wants credentials to reach {target} ({detail}): give them in the "
            "proxy URL, http://user:password@host:port"
        )
    if any(marker in lowered for marker in _TLS_MARKERS):
        return (
            f"TLS failed reaching {target} through the proxy {shown} ({detail}): a proxy that "
            "re-signs TLS needs its CA in the CA bundle (EXACTDOCS_CA_BUNDLE or SSL_CERT_FILE)"
        )
    if any(marker in lowered for marker in _PROXY_REFUSED_MARKERS):
        return f"the proxy {shown} refused the connection to {target} ({detail})"
    return f"could not reach {target} through the proxy {shown} ({detail})"


def usable_proxy(proxy: str) -> bool:
    """Whether a proxy URL names a scheme clients speak, a host, and a valid port if any.

    Args:
        proxy: The proxy URL.

    Returns:
        True when usable.
    """
    try:
        parts = urlsplit(proxy)
        _ = parts.port
    except ValueError:
        return False
    return parts.scheme.lower() in _PROXY_SCHEMES and bool(parts.hostname)


def proxy_secrets(proxy: str | None) -> list[str]:
    """The parts of a proxy URL that must never be shown: its user information and password.

    Args:
        proxy: The proxy URL.

    Returns:
        The texts to hide (as written, and percent-decoded), longest first.
    """
    if proxy is None:
        return []
    try:
        parts = urlsplit(proxy)
    except ValueError:
        return []
    userinfo, at, _ = parts.netloc.rpartition("@")
    if not at:
        return []
    password = userinfo.partition(":")[2]
    found = {userinfo, unquote(userinfo), password, unquote(password)}
    # A password of one or two characters would blank out ordinary words of the message.
    return sorted((s for s in found if len(s) >= _MIN_SECRET), key=len, reverse=True)
