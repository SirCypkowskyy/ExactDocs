"""The options, and the factory ``INDEX_BACKENDS`` names for the ``chroma`` backend."""

from collections.abc import Mapping
from pathlib import Path

from exactdocs.retrieval.adapters.driven.chroma_index._client import (
    http_connector,
    persistent_connector,
)
from exactdocs.retrieval.adapters.driven.chroma_index._vectors import ChromaVectorBackend
from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_COLLECTION_NAME,
    CHROMA_DEFAULT_COLLECTION,
    CHROMA_DEFAULT_DATABASE,
    CHROMA_DEFAULT_TENANT,
    CHROMA_DEFAULT_TIMEOUT_SECONDS,
    CHROMA_OPTIONS,
    CHROMA_TOKEN_HEADERS,
)
from exactdocs_kernel import OutboundNetwork


def _text(options: Mapping[str, object], option: str, default: str = "") -> str:
    """Read a text option.

    Args:
        options: The options.
        option: Its name.
        default: When unset or blank.

    Returns:
        The value, stripped.
    """
    return str(options.get(option) or default).strip() or default


def _token(options: Mapping[str, object]) -> str | None:
    """Read the token from ``token`` (the environment) or the file ``token_file`` names.

    Args:
        options: The options.

    Returns:
        The token, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read or is empty.
    """
    token, path = options.get("token"), options.get("token_file")
    if token and path:
        message = "set token or token_file, not both"
        raise ValueError(message)
    if path:
        try:
            token = Path(str(path)).expanduser().read_text("utf-8").strip()
        except OSError as error:
            message = f"token_file {str(path)!r} cannot be read ({type(error).__name__})"
            raise ValueError(message) from error
        if not token:
            message = f"token_file {str(path)!r} is empty"
            raise ValueError(message)
    return (str(token).strip() or None) if token else None


def _timeout(options: Mapping[str, object]) -> int:
    """Read the ``timeout`` option: whole seconds, at least one.

    Args:
        options: The options.

    Returns:
        The seconds.

    Raises:
        ValueError: It is not a whole number of seconds.
    """
    try:
        timeout = int(str(options.get("timeout", CHROMA_DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        timeout = 0
    if timeout < 1:
        message = f"timeout must be a whole number of seconds (got {options.get('timeout')!r})"
        raise ValueError(message)
    return timeout


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> ChromaVectorBackend:
    """Build the Chroma vector backend from its ``[index_backends.chroma]`` options.

    Options: ``url`` (a server or Chroma Cloud: ``http(s)://host[:port]``, port 8000, or 443
    with https, when none) or ``path`` (the embedded persistent client's directory), one of the
    two; ``collection`` (the collections' prefix, ``exactdocs``); ``tenant`` and ``database``
    (``default_tenant`` / ``default_database``); ``token`` (from the environment only) or
    ``token_file``, sent in ``token_header`` (``x-chroma-token``, or ``authorization`` as a
    bearer token); ``timeout`` (seconds per call, 30).

    Args:
        options: The options.
        network: The outbound settings (#538): a server's TLS is checked against the CA bundle
            when one is set. Chroma's HTTP client reads the proxy from the standard variables,
            which the server sets from the same settings.

    Returns:
        The backend, not connected yet.

    Raises:
        ValueError: An option is unknown, missing or invalid.
    """
    unknown = sorted(set(options) - CHROMA_OPTIONS)
    if unknown:
        message = (
            f"unknown options {', '.join(unknown)} (known: {', '.join(sorted(CHROMA_OPTIONS))})"
        )
        raise ValueError(message)
    url, path = _text(options, "url"), _text(options, "path")
    if bool(url) == bool(path):
        message = (
            "give url (a Chroma server's http(s)://host[:port], or Chroma Cloud's) or path "
            "(a local directory for the embedded client), one of the two"
        )
        raise ValueError(message)
    collection = _text(options, "collection", CHROMA_DEFAULT_COLLECTION)
    if not CHROMA_COLLECTION_NAME.fullmatch(collection):
        message = (
            f"collection {collection!r} must be letters, digits, '.', '_' and '-', starting "
            "with a letter or digit"
        )
        raise ValueError(message)
    tenant = _text(options, "tenant", CHROMA_DEFAULT_TENANT)
    database = _text(options, "database", CHROMA_DEFAULT_DATABASE)
    header = _text(options, "token_header", "x-chroma-token").lower()
    if header not in CHROMA_TOKEN_HEADERS:
        message = f"token_header must be {' or '.join(CHROMA_TOKEN_HEADERS)} (got {header!r})"
        raise ValueError(message)
    token = _token(options)
    if token and path:
        message = "token is for a server (url); the embedded client (path) takes none"
        raise ValueError(message)
    connect = (
        http_connector(
            url, tenant, database, token, header, (network or OutboundNetwork()).ca_bundle
        )
        if url
        else persistent_connector(path, tenant, database)
    )
    return ChromaVectorBackend(
        connect=connect, collection=collection, timeout=_timeout(options), secret=token
    )
