"""The options, and the factories ``INDEX_BACKENDS`` names for the ``redis`` backend."""

from collections.abc import Mapping
from pathlib import Path
from urllib.parse import SplitResult, unquote, urlsplit

from redis.asyncio import Redis

from exactdocs.retrieval.adapters.driven.redis_index._hybrid import RedisHybridVectorBackend
from exactdocs.retrieval.adapters.driven.redis_index._options import RedisSettings
from exactdocs.retrieval.adapters.driven.redis_index._search import RedisSearchBackend
from exactdocs.retrieval.adapters.driven.redis_index._vectors import RedisVectorBackend
from exactdocs.retrieval.constants._search_servers import (
    REDIS_DEFAULT_PORT,
    REDIS_DEFAULT_PREFIX,
    REDIS_DEFAULT_TIMEOUT_SECONDS,
    REDIS_FALSE,
    REDIS_OPTIONS,
    REDIS_PREFIX,
    REDIS_TLS_FILES,
    REDIS_TRUE,
)
from exactdocs.retrieval.kinds import RedisVectorAlgorithm
from exactdocs_kernel import OutboundNetwork


def _switch(options: Mapping[str, object], name: str) -> bool:
    """Read an on/off option (TOML booleans, or text from the environment).

    Args:
        options: The options.
        name: The option.

    Returns:
        Its value; off when unset.

    Raises:
        ValueError: It is neither.
    """
    value = options.get(name, False)
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in REDIS_TRUE:
        return True
    if text in REDIS_FALSE:
        return False
    message = f"{name} must be true or false (got {value!r})"
    raise ValueError(message)


def _password(options: Mapping[str, object]) -> str | None:
    """Read the password from ``password`` (the environment) or the file ``password_file`` names.

    Args:
        options: The options.

    Returns:
        The password, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read or is empty.
    """
    password, path = options.get("password"), options.get("password_file")
    if password and path:
        message = "set password or password_file, not both"
        raise ValueError(message)
    if path:
        try:
            password = Path(str(path)).expanduser().read_text("utf-8").strip()
        except OSError as error:
            message = f"password_file {str(path)!r} cannot be read ({type(error).__name__})"
            raise ValueError(message) from error
        if not password:
            message = f"password_file {str(path)!r} is empty"
            raise ValueError(message)
    return (str(password).strip() or None) if password else None


def _url(options: Mapping[str, object]) -> SplitResult:
    """Read the ``url`` option: ``redis://host[:port]`` or ``rediss://`` (TLS), database 0.

    Args:
        options: The options.

    Returns:
        The URL, split.

    Raises:
        ValueError: It is missing, holds credentials, or names another database.
    """
    url = urlsplit(str(options.get("url") or "").strip())
    if url.scheme not in {"redis", "rediss"} or not url.hostname:
        message = "url is required: the server's redis://host[:port] (rediss:// for TLS)"
        raise ValueError(message)
    if url.username or url.password:
        message = "url may not hold credentials: set username and password (or password_file)"
        raise ValueError(message)
    if unquote(url.path).strip("/") not in {"", "0"}:
        message = "url names a database other than 0: the Query Engine indexes database 0 only"
        raise ValueError(message)
    try:
        _ = url.port  # raises for a port out of range
    except ValueError as error:
        message = "url has an invalid port"
        raise ValueError(message) from error
    return url


def _tls_files(options: Mapping[str, object], *, tls: bool) -> dict[str, str | None]:
    """Read the TLS options: each a file that must be there, and only with ``rediss://``.

    Args:
        options: The options.
        tls: Whether the URL is ``rediss://``.

    Returns:
        Each option's path, or ``None`` when unset.

    Raises:
        ValueError: A file is not there, TLS is off, or a client certificate lacks its key.
    """
    files: dict[str, str | None] = {}
    for name in REDIS_TLS_FILES:
        value = str(options.get(name) or "").strip()
        path = Path(value).expanduser() if value else None
        if path is not None and not path.is_file():
            message = f"{name} {value!r} is not a file"
            raise ValueError(message)
        files[name] = str(path) if path is not None else None
    if not tls and any(files.values()):
        message = "the tls_* options need a rediss:// url"
        raise ValueError(message)
    if bool(files["tls_cert_file"]) != bool(files["tls_key_file"]):
        message = "set tls_cert_file and tls_key_file together (a client certificate)"
        raise ValueError(message)
    return files


def _timeout(options: Mapping[str, object]) -> int:
    """Read the ``timeout`` option.

    Args:
        options: The options.

    Returns:
        The seconds.

    Raises:
        ValueError: It is not a positive whole number.
    """
    try:
        timeout = int(str(options.get("timeout", REDIS_DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        timeout = 0
    if timeout < 1:
        message = f"timeout must be a whole number of seconds (got {options.get('timeout')!r})"
        raise ValueError(message)
    return timeout


def _settings(options: Mapping[str, object], network: OutboundNetwork | None) -> RedisSettings:
    """Check the ``[index_backends.redis]`` options.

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
    unknown = sorted(set(options) - REDIS_OPTIONS)
    if unknown:
        known = ", ".join(sorted(REDIS_OPTIONS))
        message = f"unknown options {', '.join(unknown)} (known: {known})"
        raise ValueError(message)
    url = _url(options)
    prefix = str(options.get("prefix") or REDIS_DEFAULT_PREFIX).strip()
    if not REDIS_PREFIX.fullmatch(prefix):
        message = f"prefix {prefix!r} must be letters, digits, '_' and '-'"
        raise ValueError(message)
    algorithm = str(options.get("vector_algorithm") or RedisVectorAlgorithm.HNSW).strip().lower()
    if algorithm not in RedisVectorAlgorithm:
        message = f"vector_algorithm must be hnsw or flat (got {algorithm!r})"
        raise ValueError(message)
    tls = url.scheme == "rediss"
    files = _tls_files(options, tls=tls)
    if tls and files["tls_ca_file"] is None:
        files["tls_ca_file"] = (network or OutboundNetwork()).ca_bundle
    timeout = _timeout(options)
    username = str(options.get("username") or "").strip() or None
    password = _password(options)

    def connect() -> Redis:
        """Make a client of the configured server.

        Returns:
            The client (no command sent yet).
        """
        return Redis(
            host=url.hostname or "",
            port=url.port or REDIS_DEFAULT_PORT,
            username=username,
            password=password,
            ssl=tls,
            ssl_ca_certs=files["tls_ca_file"],
            ssl_certfile=files["tls_cert_file"],
            ssl_keyfile=files["tls_key_file"],
            socket_timeout=timeout,
            socket_connect_timeout=timeout,
            protocol=3,
        )

    return RedisSettings(
        connect=connect,
        prefix=prefix,
        timeout_ms=timeout * 1000,
        hybrid=_switch(options, "hybrid"),
        algorithm=RedisVectorAlgorithm(algorithm),
    )


def search_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> RedisSearchBackend:
    """Build the Redis search backend from its ``[index_backends.redis]`` options.

    Options: ``url`` (required: ``redis://host[:port]``, ``rediss://`` for TLS), ``prefix`` (of
    the indexes and keys, ``exactdocs``), ``username``, ``password`` (from the environment only)
    or ``password_file``, ``tls_ca_file``, ``tls_cert_file`` and ``tls_key_file`` (with
    ``rediss://``), ``timeout`` (seconds, 10), and the vector backend's ``hybrid`` and
    ``vector_algorithm``. An invalid option raises ``ValueError``.

    Args:
        options: The options.
        network: The outbound settings (#538): their CA bundle checks a TLS server's certificate
            when the options name no CA file. An HTTP proxy does not carry this protocol: the
            server is reached directly.

    Returns:
        The backend, not connected yet.
    """
    settings = _settings(options, network)
    return RedisSearchBackend(
        connect=settings.connect, prefix=settings.prefix, timeout_ms=settings.timeout_ms
    )


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> RedisVectorBackend:
    """Build the Redis vector backend from its ``[index_backends.redis]`` options.

    Options as ``search_backend``'s, and ``hybrid`` (native hybrid search with ``FT.HYBRID``,
    off) and ``vector_algorithm`` (``hnsw``, approximate, or ``flat``, exact). An invalid
    option raises ``ValueError``.

    Args:
        options: The options.
        network: The outbound settings (#538): their CA bundle checks a TLS server's certificate
            when the options name no CA file. An HTTP proxy does not carry this protocol: the
            server is reached directly.

    Returns:
        The backend, not connected yet; with ``NativeHybrid`` when ``hybrid`` is on.
    """
    settings = _settings(options, network)
    kind = RedisHybridVectorBackend if settings.hybrid else RedisVectorBackend
    return kind(
        connect=settings.connect,
        prefix=settings.prefix,
        timeout_ms=settings.timeout_ms,
        algorithm=settings.algorithm,
    )
