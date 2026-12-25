"""The factories ``INDEX_BACKENDS`` names for the ``azure_search`` backend."""

import functools
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

from azure.core.credentials import AzureKeyCredential, TokenCredential
from azure.core.pipeline.transport import AsyncHttpTransport, AsyncioRequestsTransport
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential

from exactdocs.retrieval.adapters.driven.azure_search_index._options import (
    read_api_key,
    read_endpoint,
    read_seconds,
    read_semantic,
    read_switch,
    read_text,
    read_vector_search,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.adapters.driven.azure_search_index._search import AzureSearchBackend
from exactdocs.retrieval.adapters.driven.azure_search_index._service import (
    Connection,
    Credential,
    Service,
    ThreadedCredential,
    Transport,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._vectors import (
    AzureHybridVectorBackend,
    AzureSemanticVectorBackend,
    AzureVectorBackend,
)
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_AUTH,
    AZURE_SEARCH_DEFAULT_INDEX,
    AZURE_SEARCH_DEFAULT_INDEX_TIMEOUT_SECONDS,
    AZURE_SEARCH_DEFAULT_TIMEOUT_SECONDS,
    AZURE_SEARCH_INDEX_NAME,
    AZURE_SEARCH_OPTIONS,
)
from exactdocs_kernel import OutboundNetwork


def _credential(
    options: Mapping[str, object], key: str | None, entra: TokenCredential | None
) -> Callable[[], Credential]:
    """Choose how to authenticate, from ``auth`` (and whether a key is given).

    Args:
        options: The options.
        key: The API key, if one is given.
        entra: A sync Entra ID credential to use instead of the one ``auth`` names (tests).

    Returns:
        What makes the credential at ``open``.

    Raises:
        ValueError: ``auth`` is unknown, or does not match whether a key is given.
    """
    auth = (read_text(options, "auth") or ("api_key" if key else "default")).lower()
    if auth not in AZURE_SEARCH_AUTH:
        known = ", ".join(sorted(AZURE_SEARCH_AUTH))
        message = f"auth must be one of {known} (got {auth!r})"
        raise ValueError(message)
    client_id = read_text(options, "client_id")
    if auth == "api_key":
        if key is None:
            message = (
                "auth = api_key needs the key: EXACTDOCS_INDEX_BACKENDS__AZURE_SEARCH__API_KEY, "
                "or api_key_file"
            )
            raise ValueError(message)
        if client_id:
            message = "client_id names a managed identity: set auth = managed_identity or default"
            raise ValueError(message)
        return functools.partial(AzureKeyCredential, key)
    if key is not None:
        message = f"auth = {auth} uses Entra ID: drop api_key / api_key_file, or set auth = api_key"
        raise ValueError(message)
    if entra is not None:
        return functools.partial(ThreadedCredential, entra)

    def make() -> Credential:
        """Make the Entra ID credential (no token asked for yet).

        Returns:
            The credential.
        """
        if auth == "managed_identity":
            identity = ManagedIdentityCredential(client_id=client_id) if client_id else None
            return ThreadedCredential(identity or ManagedIdentityCredential())
        chosen = {"managed_identity_client_id": client_id} if client_id else {}
        return ThreadedCredential(DefaultAzureCredential(**chosen))

    return make


def _connection(
    options: Mapping[str, object],
    transport: Transport | None,
    credential: TokenCredential | None,
    network: OutboundNetwork | None = None,
) -> Connection:
    """Check the ``[index_backends.azure_search]`` options.

    Args:
        options: The options.
        transport: Makes the HTTP transport instead of azure-core's requests one (tests).
        credential: A sync Entra ID credential instead of the one ``auth`` names (tests).
        network: The outbound proxy, NO_PROXY and CA bundle (#538); none: direct, the system's
            trust. The transport reads no proxy variable itself.

    Returns:
        What the backends are built from.

    Raises:
        ValueError: An option is unknown, missing or invalid.
    """
    unknown = sorted(set(options) - AZURE_SEARCH_OPTIONS)
    if unknown:
        known = ", ".join(sorted(AZURE_SEARCH_OPTIONS))
        message = f"unknown options {', '.join(unknown)} (known: {known})"
        raise ValueError(message)
    endpoint = read_endpoint(options)
    index = read_text(options, "index") or AZURE_SEARCH_DEFAULT_INDEX
    if not AZURE_SEARCH_INDEX_NAME.fullmatch(index):
        message = (
            f"index {index!r} must be 2 to 100 lower-case letters, digits and single dashes, "
            "starting and ending with a letter or digit"
        )
        raise ValueError(message)
    audience = read_text(options, "audience")
    if audience is not None and urlsplit(audience).scheme != "https":
        message = "audience must be an https:// URL (e.g. https://search.azure.us)"
        raise ValueError(message)
    key = read_api_key(options)
    timeout = read_seconds(options, "timeout", AZURE_SEARCH_DEFAULT_TIMEOUT_SECONDS)
    network = network or OutboundNetwork()
    trust: Document = {} if network.ca_bundle is None else {"connection_verify": network.ca_bundle}

    def requests_transport() -> AsyncHttpTransport:
        """Make azure-core's requests transport (requests run in threads; no aiohttp).

        Returns:
            The transport: no proxy variable read, the CA bundle trusted when one is set.
        """
        return AsyncioRequestsTransport(
            connection_timeout=timeout, read_timeout=timeout, use_env_settings=False, **trust
        )

    return Connection(
        endpoint=endpoint,
        credential=_credential(options, key, credential),
        transport=transport or requests_transport,
        index=index,
        index_timeout=read_seconds(
            options, "index_timeout", AZURE_SEARCH_DEFAULT_INDEX_TIMEOUT_SECONDS
        ),
        audience=audience,
        hidden=(key,) if key else (),
        proxy=network.proxy_for(endpoint),
    )


def search_backend(
    options: Mapping[str, object],
    *,
    transport: Transport | None = None,
    credential: TokenCredential | None = None,
    network: OutboundNetwork | None = None,
) -> AzureSearchBackend:
    """Build the Azure AI Search search backend from its ``[index_backends.azure_search]`` options.

    Options: ``endpoint`` (``https://<service>.search.windows.net``), ``index`` (``exactdocs``),
    ``auth`` (``api_key`` when a key is given, else ``default``; or ``managed_identity``),
    ``api_key`` (from the environment only) or ``api_key_file``, ``client_id`` (a user-assigned
    managed identity), ``audience`` (a sovereign cloud's), ``timeout`` (seconds, 10),
    ``index_timeout`` (seconds, 60), and the vector backend's ``hybrid``, ``vector_search`` and
    ``semantic_configuration``. An invalid option raises ``ValueError``.

    Args:
        options: The options.
        transport: Makes the HTTP transport instead of azure-core's requests one (tests).
        credential: A sync Entra ID credential instead of the one ``auth`` names (tests).
        network: The outbound proxy, NO_PROXY and CA bundle (#538). Entra ID's own calls
            follow the standard variables, which the server sets from the same settings.

    Returns:
        The backend, not connected yet.
    """
    read_semantic(options, hybrid=read_switch(options, "hybrid", default=True))
    read_vector_search(options)
    return AzureSearchBackend(
        service=Service(connection=_connection(options, transport, credential, network))
    )


def vector_backend(
    options: Mapping[str, object],
    *,
    transport: Transport | None = None,
    credential: TokenCredential | None = None,
    network: OutboundNetwork | None = None,
) -> AzureVectorBackend | AzureHybridVectorBackend | AzureSemanticVectorBackend:
    """Build the Azure AI Search vector backend from its ``[index_backends.azure_search]`` options.

    Options as ``search_backend``'s, and ``hybrid`` (native hybrid search, on: a space's
    documents carry the words too), ``vector_search`` (``approximate``, HNSW, or ``exact``) and
    ``semantic_configuration`` (the name of the semantic configuration whose semantic ranker
    reranks hybrid searches that ask for reranking; unset: never used). An invalid option raises
    ``ValueError``.

    Args:
        options: The options.
        transport: Makes the HTTP transport instead of azure-core's requests one (tests).
        credential: A sync Entra ID credential instead of the one ``auth`` names (tests).
        network: The outbound proxy, NO_PROXY and CA bundle (#538). Entra ID's own calls
            follow the standard variables, which the server sets from the same settings.

    Returns:
        The backend, not connected yet; with ``NativeHybrid`` when ``hybrid`` is on, and
        ``NativeRerank`` too with ``semantic_configuration``.
    """
    hybrid = read_switch(options, "hybrid", default=True)
    semantic = read_semantic(options, hybrid=hybrid)
    vectors = AzureVectorBackend(
        service=Service(connection=_connection(options, transport, credential, network)),
        words=hybrid,
        exact=read_vector_search(options),
        semantic=semantic,
    )
    if semantic is not None:
        return AzureSemanticVectorBackend(vectors=vectors)
    return AzureHybridVectorBackend(vectors=vectors) if hybrid else vectors
