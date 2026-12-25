"""Checking the ``[index_backends.libsql]`` options."""

import importlib.util
import math
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from exactdocs.retrieval.adapters.driven.libsql_index._engines import Engine, FileEngine, HttpEngine
from exactdocs.retrieval.adapters.driven.libsql_index._settings import LibsqlOptions
from exactdocs.retrieval.constants._embedded import (
    LIBSQL_COMPRESSIONS,
    LIBSQL_DEFAULT_COMPRESSION,
    LIBSQL_DEFAULT_PREFIX,
    LIBSQL_DEFAULT_TIMEOUT_SECONDS,
    LIBSQL_OPTIONS,
    LIBSQL_PREFIX,
    LIBSQL_URL_SCHEMES,
)
from exactdocs_kernel import OutboundNetwork


def _text(options: Mapping[str, object], name: str) -> str | None:
    """Read a text option; blank is unset.

    Args:
        options: The options.
        name: The option.

    Returns:
        The trimmed text, or ``None``.

    Raises:
        TypeError: It is not text.
    """
    value = options.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        message = f"{name} must be text"
        raise TypeError(message)
    return value.strip() or None


def _as_float(value: object) -> float:
    """Read a number given as a number or as text; NaN when it is neither.

    Args:
        value: The option's value.

    Returns:
        The number, or NaN.
    """
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return math.nan
    try:
        return float(value)
    except ValueError:
        return math.nan


def _number(options: Mapping[str, object], name: str) -> float | None:
    """Read a positive number option (from the environment it comes as text).

    Args:
        options: The options.
        name: The option.

    Returns:
        The number, or ``None`` when unset.

    Raises:
        ValueError: It is not a positive number.
    """
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    number = _as_float(value)
    if not math.isfinite(number) or number <= 0:
        message = f"{name} must be a positive number"
        raise ValueError(message)
    return number


def _token(options: Mapping[str, object]) -> str | None:
    """Read the auth token from ``auth_token`` or ``auth_token_file``.

    Args:
        options: The options.

    Returns:
        The token, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read (its content is never shown).
    """
    token, path = _text(options, "auth_token"), _text(options, "auth_token_file")
    if token is not None and path is not None:
        message = "set auth_token or auth_token_file, not both"
        raise ValueError(message)
    if path is None:
        return token
    try:
        return Path(path).expanduser().read_text("utf-8").strip() or None
    except OSError as error:
        message = f"auth_token_file cannot be read ({type(error).__name__})"
        raise ValueError(message) from None


def _file_engine(url: str, token: str | None) -> Engine:
    """Make the engine of a local file.

    Args:
        url: ``file:<path>``, ``file://<path>`` or a path.
        token: The auth token (must be unset).

    Returns:
        The engine (not open yet).

    Raises:
        ValueError: A token is set, or the ``libsql`` extra is not installed.
    """
    if token is not None:
        message = "auth_token is for a libSQL server, not a local file"
        raise ValueError(message)
    if importlib.util.find_spec("libsql") is None:
        message = (
            "a local libSQL file needs the libsql extra: pip install 'exactdocs[libsql]' "
            "(or name a libSQL server: libsql://, https:// or http://)"
        )
        raise ValueError(message)
    path = url.removeprefix("file://").removeprefix("file:")
    return FileEngine(path=str(Path(path).expanduser()))


def _engine(url: str, token: str | None, timeout: float, network: OutboundNetwork) -> Engine:
    """Make the engine the URL names: a server over HTTP, or a local file.

    Args:
        url: The ``url`` option.
        token: The auth token, for a server.
        timeout: Seconds one request to a server may take.
        network: The outbound settings a server is reached with.

    Returns:
        The engine (not open yet).

    Raises:
        ValueError: The URL is not a libSQL server's or a file's.
    """
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme in {"", "file"}:
        return _file_engine(url, token)
    if scheme not in LIBSQL_URL_SCHEMES or not parts.hostname:
        message = (
            "url must be libsql://host, https://host, http://host[:port], or a local file "
            "(file:<path>)"
        )
        raise ValueError(message)
    if parts.path.strip("/") or parts.username or parts.password:
        message = "url must name the server only (no path, user or password: use auth_token)"
        raise ValueError(message)
    tls = parse_qs(parts.query).get("tls", ["1"])[-1] != "0"
    http = ("https" if tls else "http") if scheme == "libsql" else scheme
    return HttpEngine(url=f"{http}://{parts.netloc}", token=token, timeout=timeout, network=network)


def checked_options(
    options: Mapping[str, object], network: OutboundNetwork | None
) -> LibsqlOptions:
    """Check the ``[index_backends.libsql]`` options.

    Args:
        options: The options, from the TOML file or the environment.
        network: The outbound settings (#538); none: direct, the system's trust.

    Returns:
        The checked options.

    Raises:
        ValueError: An option is unknown or invalid.
    """
    unknown = sorted(set(options) - LIBSQL_OPTIONS)
    if unknown:
        message = (
            f"unknown option(s) {', '.join(unknown)}; the libsql backend takes "
            f"{', '.join(sorted(LIBSQL_OPTIONS))}"
        )
        raise ValueError(message)
    url = _text(options, "url")
    if url is None:
        message = "url is required: libsql://host, https://host or file:<path>"
        raise ValueError(message)
    prefix = _text(options, "prefix") or LIBSQL_DEFAULT_PREFIX
    if not LIBSQL_PREFIX.fullmatch(prefix):
        message = "prefix must start with a letter and hold letters, digits and _ (at most 40)"
        raise ValueError(message)
    compression = (_text(options, "compress_neighbors") or LIBSQL_DEFAULT_COMPRESSION).lower()
    if compression not in LIBSQL_COMPRESSIONS:
        message = f"compress_neighbors must be one of {', '.join(sorted(LIBSQL_COMPRESSIONS))}"
        raise ValueError(message)
    neighbours = _number(options, "max_neighbors")
    if neighbours is not None and not neighbours.is_integer():
        message = "max_neighbors must be a whole number"
        raise ValueError(message)
    timeout = _number(options, "timeout") or LIBSQL_DEFAULT_TIMEOUT_SECONDS
    return LibsqlOptions(
        engine=_engine(url, _token(options), timeout, network or OutboundNetwork()),
        prefix=prefix,
        compress_neighbors=compression,
        max_neighbors=None if neighbours is None else int(neighbours),
    )
