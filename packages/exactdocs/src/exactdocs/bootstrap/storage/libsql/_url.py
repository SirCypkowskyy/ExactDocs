"""The server and the token a database URL names."""

from sqlalchemy.engine import URL

from exactdocs.bootstrap.storage.constants import LIBSQL_TLS_KEY, LIBSQL_TOKEN_KEY


def server_url(url: URL) -> str:
    """Name the server a ``sqlite+libsql://`` URL points at, as the driver takes it.

    Args:
        url: The database URL (``sqlite+libsql://host[:port][?tls=0]``).

    Returns:
        ``https://host[:port]``, or ``http://host[:port]`` with ``tls=0``.
    """
    tls = url.query.get(LIBSQL_TLS_KEY, "1")
    if isinstance(tls, tuple):
        tls = tls[-1] if tls else "1"
    scheme = "http" if tls == "0" else "https"
    netloc = url.host or ""
    if ":" in netloc:  # an IPv6 address
        netloc = f"[{netloc}]"
    if url.port:
        netloc = f"{netloc}:{url.port}"
    return f"{scheme}://{netloc}"


def auth_token(url: URL) -> str | None:
    """Read the server's token from the URL (``?authToken=...``, as Turso writes it).

    Args:
        url: The database URL.

    Returns:
        The token, or ``None`` for a server without authentication.
    """
    token = url.query.get(LIBSQL_TOKEN_KEY)
    if isinstance(token, tuple):
        token = token[-1] if token else None
    return token or None
