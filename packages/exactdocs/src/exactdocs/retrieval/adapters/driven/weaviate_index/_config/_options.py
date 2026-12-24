"""Checking the options."""

from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

import weaviate
from grpc import ssl_channel_credentials
from weaviate import WeaviateAsyncClient
from weaviate.classes.init import AdditionalConfig, Auth, GrpcConfig, Proxies, Timeout
from weaviate.classes.query import HybridFusion

from exactdocs.retrieval.adapters.driven.weaviate_index._config._endpoint import Endpoint
from exactdocs.retrieval.adapters.driven.weaviate_index._config._settings import WeaviateOptions
from exactdocs.retrieval.constants._search_servers import (
    WEAVIATE_COLLECTION_NAME,
    WEAVIATE_DEFAULT_ALPHA,
    WEAVIATE_DEFAULT_COLLECTION,
    WEAVIATE_DEFAULT_GRPC_PORT,
    WEAVIATE_DEFAULT_TIMEOUT_SECONDS,
    WEAVIATE_FUSIONS,
    WEAVIATE_INIT_TIMEOUT_SECONDS,
    WEAVIATE_OPTIONS,
)
from exactdocs_kernel import OutboundNetwork


def _api_key(options: Mapping[str, object]) -> str | None:
    """Read the API key from ``api_key`` (the environment) or the file ``api_key_file`` names.

    Args:
        options: The options.

    Returns:
        The key, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read or is empty.
    """
    key, path = options.get("api_key"), options.get("api_key_file")
    if key and path:
        message = "set api_key or api_key_file, not both"
        raise ValueError(message)
    if path:
        try:
            key = Path(str(path)).expanduser().read_text("utf-8").strip()
        except OSError as error:
            message = f"api_key_file {str(path)!r} cannot be read ({type(error).__name__})"
            raise ValueError(message) from error
        if not key:
            message = f"api_key_file {str(path)!r} is empty"
            raise ValueError(message)
    return (str(key).strip() or None) if key else None


def endpoint_of(option: str, url: str, default_port: int | None) -> Endpoint:
    """Read an ``http(s)://host[:port]`` option.

    Args:
        option: The option's name, for messages.
        url: Its value.
        default_port: The port when none is given; ``None``: 443 for https, 8080 for http.

    Returns:
        The endpoint.

    Raises:
        ValueError: It is not such a URL.
    """
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        message = f"{option} must be http(s)://host[:port] (got {url!r})"
        raise ValueError(message)
    secure = parts.scheme == "https"
    try:
        port = parts.port
    except ValueError as error:
        message = f"{option} has an invalid port (got {url!r})"
        raise ValueError(message) from error
    if port is None:
        port = default_port if default_port is not None else (443 if secure else 8080)
    return Endpoint(host=parts.hostname, port=port, secure=secure)


def grpc_endpoint(options: Mapping[str, object], http: Endpoint) -> Endpoint:
    """Read ``grpc_url``, or derive it: Weaviate Cloud's ``grpc-<host>:443``, else port 50051.

    Args:
        options: The options.
        http: The REST endpoint.

    Returns:
        The gRPC endpoint.
    """
    given = str(options.get("grpc_url") or "").strip()
    if given:
        return endpoint_of("grpc_url", given, 443 if given.startswith("https") else 50051)
    if http.secure and http.host.endswith((".weaviate.cloud", ".weaviate.network")):
        return Endpoint(host=f"grpc-{http.host}", port=443, secure=True)
    return Endpoint(host=http.host, port=WEAVIATE_DEFAULT_GRPC_PORT, secure=http.secure)


def _number(options: Mapping[str, object], name: str, default: float) -> float:
    """Read a number option (TOML numbers, or text from the environment).

    Args:
        options: The options.
        name: The option.
        default: Its value when unset.

    Returns:
        The number.

    Raises:
        ValueError: It is not a number.
    """
    value = options.get(name, default)
    try:
        return float(str(value))
    except ValueError:
        message = f"{name} must be a number (got {value!r})"
        raise ValueError(message) from None


def _outbound(
    network: OutboundNetwork, http: Endpoint, grpc: Endpoint
) -> tuple[Proxies, GrpcConfig | None]:
    """The client's proxies for REST and gRPC, and the gRPC channel trusting the CA bundle.

    Args:
        network: The outbound settings.
        http: The REST endpoint.
        grpc: The gRPC endpoint.

    Returns:
        The proxies (none where ``NO_PROXY`` lists the host), and the gRPC configuration
        (``None`` without a CA bundle: certifi's trust).
    """
    rest = {"https" if http.secure else "http": network.proxy_for(http.url)}
    proxies = Proxies(**rest, grpc=network.proxy_for(grpc.url))
    # shortcut: the CA bundle reaches gRPC only; the client builds its REST transport with
    # certifi's trust and takes no `verify`. Pass it to REST once the client accepts one.
    if network.ca_bundle is None:
        return proxies, None
    roots = Path(network.ca_bundle).read_bytes()
    return proxies, GrpcConfig(credentials=ssl_channel_credentials(root_certificates=roots))


def checked_options(
    options: Mapping[str, object], network: OutboundNetwork | None
) -> WeaviateOptions:
    """Validate the options and make the client factory.

    Options: ``url`` (required: the REST endpoint ``http(s)://host[:port]``, port 8080 or 443
    when none), ``grpc_url`` (the gRPC endpoint; the same host on port 50051 by default, or
    Weaviate Cloud's ``grpc-<host>:443``), ``collection`` (the collections' prefix,
    ``ExactDocs``), ``api_key`` (from the environment only) or ``api_key_file``, ``timeout``
    (seconds, 10), ``alpha`` (native hybrid's weight of the vector, 0.5) and ``fusion``
    (``relative_score`` or ``ranked``). REST and gRPC go through the outbound proxy unless
    ``NO_PROXY`` lists their host (#538); the client reads no proxy variable itself.

    Args:
        options: The options.
        network: The outbound proxy, NO_PROXY and CA bundle; none: direct, the client's trust.

    Returns:
        What the backends are built from.

    Raises:
        ValueError: An option is unknown, missing or invalid.
    """
    unknown = sorted(set(options) - WEAVIATE_OPTIONS)
    if unknown:
        known = ", ".join(sorted(WEAVIATE_OPTIONS))
        message = f"unknown options {', '.join(unknown)} (known: {known})"
        raise ValueError(message)
    url = str(options.get("url") or "").strip()
    if not url:
        message = "url is required: the Weaviate server's http(s)://host[:port]"
        raise ValueError(message)
    http = endpoint_of("url", url, None)
    grpc = grpc_endpoint(options, http)
    collection = str(options.get("collection") or WEAVIATE_DEFAULT_COLLECTION).strip()
    if not WEAVIATE_COLLECTION_NAME.fullmatch(collection):
        message = f"collection {collection!r} must be a letter, then letters, digits and '_'"
        raise ValueError(message)
    timeout = _number(options, "timeout", WEAVIATE_DEFAULT_TIMEOUT_SECONDS)
    if timeout <= 0:
        message = f"timeout must be a positive number of seconds (got {options.get('timeout')!r})"
        raise ValueError(message)
    alpha = _number(options, "alpha", WEAVIATE_DEFAULT_ALPHA)
    if not 0 <= alpha <= 1:
        message = f"alpha must be between 0 and 1 (got {options.get('alpha')!r})"
        raise ValueError(message)
    fusion = str(options.get("fusion") or "relative_score").strip().lower()
    if fusion not in WEAVIATE_FUSIONS:
        message = f"fusion must be relative_score or ranked (got {fusion!r})"
        raise ValueError(message)
    api_key = _api_key(options)
    proxies, channel = _outbound(network or OutboundNetwork(), http, grpc)

    def connect() -> WeaviateAsyncClient:
        """Make a client of the configured server.

        Returns:
            The client (not connected yet).
        """
        return weaviate.use_async_with_custom(
            http_host=http.host,
            http_port=http.port,
            http_secure=http.secure,
            grpc_host=grpc.host,
            grpc_port=grpc.port,
            grpc_secure=grpc.secure,
            auth_credentials=None if api_key is None else Auth.api_key(api_key),
            skip_init_checks=True,  # no pypi.org lookup; ``open()`` pings gRPC itself
            additional_config=AdditionalConfig(
                timeout=Timeout(init=WEAVIATE_INIT_TIMEOUT_SECONDS, query=timeout, insert=timeout),
                proxies=proxies,
                trust_env=False,
                grpc_config=channel,
            ),
        )

    return WeaviateOptions(
        connect=connect,
        collection=collection,
        alpha=alpha,
        fusion=HybridFusion.RANKED if fusion == "ranked" else HybridFusion.RELATIVE_SCORE,
        deadline=timeout,
    )
