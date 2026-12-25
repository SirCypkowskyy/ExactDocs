"""The factory ``INDEX_BACKENDS`` names for the ``qdrant`` backend."""

from collections.abc import Mapping
from typing import Any

from qdrant_client import AsyncQdrantClient

from exactdocs.retrieval.adapters.driven.qdrant_index._hybrid import QdrantHybridVectorBackend
from exactdocs.retrieval.adapters.driven.qdrant_index._options import api_key_of, switch
from exactdocs.retrieval.adapters.driven.qdrant_index._vectors import QdrantVectorBackend
from exactdocs.retrieval.constants._vector_databases import (
    QDRANT_COLLECTION_NAME,
    QDRANT_DEFAULT_COLLECTION,
    QDRANT_DEFAULT_TIMEOUT_SECONDS,
    QDRANT_OPTIONS,
)
from exactdocs_kernel import OutboundNetwork


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> QdrantVectorBackend:
    """Build the Qdrant vector backend from its ``[index_backends.qdrant]`` options.

    Options: ``url`` (required: ``http(s)://host[:port]``, port 6333 when none), ``collection``
    (the collections' prefix, ``exactdocs``), ``api_key`` (from the environment only) or
    ``api_key_file``, ``timeout`` (seconds, 10), ``hybrid`` (native hybrid search, off),
    ``on_disk`` (dense vectors memory-mapped from disk, off) and ``quantization`` (``none`` or
    ``scalar``: int8 copies kept in memory). The server is reached through the outbound proxy
    unless ``NO_PROXY`` lists it, trusting the CA bundle when one is set (#538); the client
    reads no proxy variable itself.

    Args:
        options: The options.
        network: The outbound proxy, NO_PROXY and CA bundle; none: direct, the system's trust.

    Returns:
        The backend, not connected yet; with ``NativeHybrid`` when ``hybrid`` is on.

    Raises:
        ValueError: An option is unknown, missing or invalid.
    """
    unknown = sorted(set(options) - QDRANT_OPTIONS)
    if unknown:
        message = (
            f"unknown options {', '.join(unknown)} (known: {', '.join(sorted(QDRANT_OPTIONS))})"
        )
        raise ValueError(message)
    url = str(options.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        message = "url is required: the Qdrant server's http(s)://host[:port]"
        raise ValueError(message)
    collection = str(options.get("collection") or QDRANT_DEFAULT_COLLECTION).strip()
    if not QDRANT_COLLECTION_NAME.fullmatch(collection):
        message = f"collection {collection!r} must be letters, digits, '_' and '-'"
        raise ValueError(message)
    try:
        timeout = int(str(options.get("timeout", QDRANT_DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        timeout = 0
    if timeout < 1:
        message = f"timeout must be a whole number of seconds (got {options.get('timeout')!r})"
        raise ValueError(message)
    quantization = str(options.get("quantization") or "none").strip().lower()
    if quantization not in {"none", "scalar"}:
        message = f"quantization must be none or scalar (got {quantization!r})"
        raise ValueError(message)
    api_key = api_key_of(options)
    network = network or OutboundNetwork()
    http: dict[str, Any] = {"trust_env": False, "proxy": network.proxy_for(url)}
    if (trust := network.tls_context()) is not None:
        http["verify"] = trust

    def connect() -> AsyncQdrantClient:
        """Make a client of the configured server.

        Returns:
            The client (no request sent yet).
        """
        return AsyncQdrantClient(
            url=url, api_key=api_key, timeout=timeout, check_compatibility=False, **http
        )

    kind = QdrantHybridVectorBackend if switch(options, "hybrid") else QdrantVectorBackend
    return kind(
        connect=connect,
        collection=collection,
        on_disk=switch(options, "on_disk"),
        quantization=quantization == "scalar",
    )
