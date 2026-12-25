"""The factories ``INDEX_BACKENDS`` names for the ``mongodb`` backend."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from pymongo import AsyncMongoClient

from exactdocs.retrieval.adapters.driven.mongodb_index._documents import Document
from exactdocs.retrieval.adapters.driven.mongodb_index._hybrid import MongoHybridVectorBackend
from exactdocs.retrieval.adapters.driven.mongodb_index._options import (
    MongoSettings,
    read_name,
    read_password,
    read_seconds,
    read_switch,
    read_url,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._search import MongoSearchBackend
from exactdocs.retrieval.adapters.driven.mongodb_index._vectors import MongoVectorBackend
from exactdocs.retrieval.constants._search_servers import (
    MONGODB_DEFAULT_COLLECTION,
    MONGODB_DEFAULT_DATABASE,
    MONGODB_DEFAULT_INDEX_TIMEOUT_SECONDS,
    MONGODB_DEFAULT_TIMEOUT_SECONDS,
    MONGODB_OPTIONS,
    MONGODB_VECTOR_SEARCH,
)
from exactdocs_kernel import OutboundNetwork


def _uses_tls(url: str) -> bool:
    """Whether a connection string asks for TLS (``mongodb+srv://`` does by default).

    Args:
        url: The connection string.

    Returns:
        True for ``mongodb+srv://`` without ``tls=false``, or ``tls=true`` / ``ssl=true``.
    """
    query = {k.lower(): v.lower() for k, v in parse_qsl(urlsplit(url).query)}
    asked = query.get("tls", query.get("ssl"))
    if asked is not None:
        return asked == "true"
    return url.lower().startswith("mongodb+srv://")


def _settings(options: Mapping[str, object], network: OutboundNetwork | None) -> MongoSettings:
    """Check the ``[index_backends.mongodb]`` options.

    Args:
        options: The options.
        network: The outbound settings (#538): their CA bundle checks a TLS server's certificate
            when the options name no CA file. An HTTP proxy does not carry this protocol: the
            server is reached directly.

    Returns:
        What the backends are built from.

    Raises:
        ValueError: An option is unknown, missing or invalid.
    """
    unknown = sorted(set(options) - MONGODB_OPTIONS)
    if unknown:
        known = ", ".join(sorted(MONGODB_OPTIONS))
        message = f"unknown options {', '.join(unknown)} (known: {known})"
        raise ValueError(message)
    url = read_url(options)
    username = str(options.get("username") or "").strip() or None
    password = read_password(options)
    timeout_ms = read_seconds(options, "timeout", MONGODB_DEFAULT_TIMEOUT_SECONDS) * 1000
    search = str(options.get("vector_search") or "approximate").strip().lower()
    if search not in MONGODB_VECTOR_SEARCH:
        message = f"vector_search must be approximate or exact (got {search!r})"
        raise ValueError(message)
    in_url = urlsplit(url).password
    # Only what is set: a None would override the user or password the connection string names.
    credentials: dict[str, Any] = {}
    if username:
        credentials["username"] = username
    if password:
        credentials["password"] = password
    hidden = tuple(s for s in (password, in_url) if s)
    ca_bundle = (network or OutboundNetwork()).ca_bundle
    if ca_bundle is not None and _uses_tls(url) and "tlscafile=" not in url.lower():
        credentials["tlsCAFile"] = ca_bundle

    def connect() -> AsyncMongoClient[Document]:
        """Make a client of the configured server.

        Returns:
            The client (it connects on its first command).
        """
        return AsyncMongoClient(
            url,
            appname="exactdocs",
            timeoutMS=timeout_ms,
            serverSelectionTimeoutMS=timeout_ms,
            connectTimeoutMS=timeout_ms,
            **credentials,
        )

    return MongoSettings(
        connect=connect,
        database=read_name(options, "database", MONGODB_DEFAULT_DATABASE),
        collection=read_name(options, "collection", MONGODB_DEFAULT_COLLECTION),
        index_timeout=read_seconds(options, "index_timeout", MONGODB_DEFAULT_INDEX_TIMEOUT_SECONDS),
        hidden=hidden,
        hybrid=read_switch(options, "hybrid", default=True),
        exact=search == "exact",
    )


def search_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> MongoSearchBackend:
    """Build the MongoDB search backend from its ``[index_backends.mongodb]`` options.

    Options: ``url`` (a ``mongodb://`` or ``mongodb+srv://`` connection string without a
    password) or ``url_file`` (a file holding the whole connection string), ``username``,
    ``password`` (from the environment only) or ``password_file``, ``database`` (``exactdocs``),
    ``collection`` (``chunks``), ``timeout`` (seconds, 10), ``index_timeout`` (seconds, 120), and
    the vector backend's ``hybrid`` and ``vector_search``. An invalid option raises
    ``ValueError``.

    Args:
        options: The options.
        network: The outbound settings (#538): their CA bundle checks a TLS server's certificate
            when the options name no CA file. An HTTP proxy does not carry this protocol: the
            server is reached directly.

    Returns:
        The backend, not connected yet.
    """
    settings = _settings(options, network)
    return MongoSearchBackend(
        connect=settings.connect,
        database=settings.database,
        collection=settings.collection,
        index_timeout=settings.index_timeout,
        hidden=settings.hidden,
    )


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> MongoVectorBackend:
    """Build the MongoDB vector backend from its ``[index_backends.mongodb]`` options.

    Options as ``search_backend``'s, and ``hybrid`` (native hybrid search, on: a space's
    documents carry the words too) and ``vector_search`` (``approximate``, HNSW, or ``exact``).
    An invalid option raises ``ValueError``.

    Args:
        options: The options.
        network: The outbound settings (#538): their CA bundle checks a TLS server's certificate
            when the options name no CA file. An HTTP proxy does not carry this protocol: the
            server is reached directly.

    Returns:
        The backend, not connected yet; with ``NativeHybrid`` when ``hybrid`` is on.
    """
    settings = _settings(options, network)
    kind = MongoHybridVectorBackend if settings.hybrid else MongoVectorBackend
    return kind(
        connect=settings.connect,
        database=settings.database,
        collection=settings.collection,
        index_timeout=settings.index_timeout,
        hidden=settings.hidden,
        exact=settings.exact,
    )
