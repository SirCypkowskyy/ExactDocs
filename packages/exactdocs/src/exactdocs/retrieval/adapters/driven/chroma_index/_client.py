"""Making a client of a Chroma server or of a local directory, and closing it."""

from collections.abc import Callable
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

import chromadb
from chromadb.api.client import Client
from chromadb.config import Settings

from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_TOKEN_HEADERS,
)

type Connect = Callable[[], Client]
"""Makes a new client (it answers, or raises); called by each ``open()``, in a worker thread."""


def close_client(client: Client) -> None:
    """Close a client, and its HTTP connections.

    ``Client.close()`` stops the client's components but leaves the connection pools of its
    HTTP client (and of the admin client it checks the tenant with) to the garbage collector
    (chromadb 1.5.9). Each HTTP client has systems of its own, so closing those pools here never
    affects another client; the embedded client has none.

    Args:
        client: The client.
    """
    servers = [
        getattr(c, "_server", None) for c in (client, getattr(client, "_admin_client", None))
    ]
    client.close()
    for server in servers:
        pool_close = getattr(getattr(server, "_session", None), "close", None)
        if callable(pool_close):
            pool_close()


def http_connector(
    url: str, tenant: str, database: str, token: str | None, header: str, ca_bundle: str | None
) -> Callable[[], Client]:
    """Make the connector of a Chroma server (or Chroma Cloud).

    Args:
        url: ``http(s)://host[:port]``.
        tenant: The tenant.
        database: The database.
        token: The token, if any.
        header: The header the token is sent in.
        ca_bundle: The CA bundle a ``https`` server's certificate is checked against; the
            client's default when ``None``.

    Returns:
        What makes a client of it (which checks the tenant and database, so the server answers).

    Raises:
        ValueError: The URL is not ``http(s)://host[:port]``.
    """
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        port = -1
    extra = parts.path.strip("/") or parts.query or parts.fragment or parts.username
    bad_port = port is not None and port < 1
    if parts.scheme not in {"http", "https"} or not parts.hostname or extra or bad_port:
        message = f"url {url!r} must be http(s)://host[:port] (no path, no credentials)"
        raise ValueError(message)
    ssl = parts.scheme == "https"
    host = parts.hostname
    port = port or (443 if ssl else 8000)
    headers = {header: f"{CHROMA_TOKEN_HEADERS[header]}{token}"} if token else None

    def connect() -> Client:
        """Make a client of the configured server.

        Returns:
            The client, once the server answered for the tenant and database.
        """
        client = chromadb.HttpClient(
            host=host,
            port=port,
            ssl=ssl,
            headers=dict(headers) if headers else None,
            settings=Settings(anonymized_telemetry=False, chroma_server_ssl_verify=ca_bundle),
            tenant=tenant,
            database=database,
        )
        return cast("Client", client)  # what both constructors build, typed as its protocol

    return connect


def persistent_connector(path: str, tenant: str, database: str) -> Callable[[], Client]:
    """Make the connector of the embedded persistent client.

    Args:
        path: The directory Chroma keeps its files in (created when missing).
        tenant: The tenant.
        database: The database.

    Returns:
        What makes the client.

    Raises:
        ValueError: The installed ``chromadb`` is the HTTP-only client.
    """
    if chromadb.is_client:
        message = (
            "path needs the embedded client, which the HTTP-only chromadb-client does not have: "
            "install exactdocs[chroma-local] instead of exactdocs[chroma], or give a url"
        )
        raise ValueError(message)
    directory = Path(path).expanduser()

    def connect() -> Client:
        """Open the directory.

        Returns:
            The client.
        """
        directory.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(
            path=directory,
            settings=Settings(anonymized_telemetry=False),
            tenant=tenant,
            database=database,
        )
        return cast("Client", client)  # what both constructors build, typed as its protocol

    return connect
