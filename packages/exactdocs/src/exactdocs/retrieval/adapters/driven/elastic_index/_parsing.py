"""Check a backend's options table and read its secrets."""

import math
from collections.abc import Collection, Mapping
from pathlib import Path

from exactdocs.retrieval.adapters.driven.elastic_index._options import ElasticOptions
from exactdocs.retrieval.constants._search_servers import (
    ELASTIC_INDEX_PREFIX,
    ELASTIC_MAX_CANDIDATES,
    ELASTIC_NUM_CANDIDATES,
    ELASTIC_OPTIONS,
    ELASTIC_PREFIX_PATTERN,
    ELASTIC_REFRESH,
    ELASTIC_REQUEST_TIMEOUT,
)


def parse_options(
    backend: str, options: Mapping[str, object], secrets: Collection[str]
) -> ElasticOptions:
    """Check a backend's options table and read its secrets.

    Args:
        backend: The backend's name, for messages.
        options: The table (``[index_backends.<name>]`` or the environment's values: strings).
        secrets: The secrets the engine takes (``api_key``, ``password``, ``token``), each also
            as ``<secret>_file``.

    Returns:
        The options.

    Raises:
        ValueError: An option is unknown, missing or invalid, a secret is given twice, or a
            secret file cannot be read.
    """
    given = {str(k).lower(): v for k, v in options.items() if v is not None and str(v)}
    known = ELASTIC_OPTIONS | set(secrets) | {f"{s}_file" for s in secrets}
    unknown = sorted(set(given) - known)
    if unknown:
        message = f"unknown option(s) {', '.join(unknown)} (known: {', '.join(sorted(known))})"
        raise ValueError(message)
    urls = tuple(u.strip() for u in str(given.get("url", "")).split(",") if u.strip())
    if not urls:
        message = f"`url` is required: the {backend} cluster's URL (https://host:9200)"
        raise ValueError(message)
    for url in urls:
        if not url.startswith(("http://", "https://")):
            message = (
                "`url` must start with http:// or https://"  # never echoed: it may hold a password
            )
            raise ValueError(message)
    prefix = str(given.get("index_prefix", ELASTIC_INDEX_PREFIX))
    if not ELASTIC_PREFIX_PATTERN.fullmatch(prefix):
        message = (
            f"`index_prefix` {prefix!r} must be lower case letters, digits, `_` and `-`, starting "
            "with a letter or digit, at most 100 characters"
        )
        raise ValueError(message)
    read = {s: _secret(given, s) for s in secrets}
    refresh = str(given.get("refresh", "wait_for")).lower()
    if refresh not in ELASTIC_REFRESH:
        message = f"`refresh` must be one of {', '.join(sorted(ELASTIC_REFRESH))}"
        raise ValueError(message)
    if read.get("password") is not None and "username" not in given:
        message = "`password` needs `username`"
        raise ValueError(message)
    ca_certs = str(given["ca_certs"]) if "ca_certs" in given else None
    if ca_certs is not None and not Path(ca_certs).is_file():
        message = f"`ca_certs` {ca_certs!r} is not a readable file"
        raise ValueError(message)
    replicas = given.get("number_of_replicas")
    return ElasticOptions(
        urls=urls,
        index_prefix=prefix,
        api_key=read.get("api_key"),
        username=str(given["username"]) if "username" in given else None,
        password=read.get("password"),
        token=read.get("token"),
        ca_certs=ca_certs,
        verify_certs=_flag(given.get("verify_certs", True), "verify_certs"),
        request_timeout=_seconds(given.get("request_timeout", ELASTIC_REQUEST_TIMEOUT)),
        number_of_shards=_count(given.get("number_of_shards", 1), "number_of_shards", 1),
        number_of_replicas=None if replicas is None else _count(replicas, "number_of_replicas", 0),
        num_candidates=min(
            _count(given.get("num_candidates", ELASTIC_NUM_CANDIDATES), "num_candidates", 1),
            ELASTIC_MAX_CANDIDATES,
        ),
        refresh=refresh,
    )


def _secret(given: Mapping[str, object], name: str) -> str | None:
    """Read a secret from its option or from the file ``<name>_file`` names.

    Args:
        given: The options.
        name: The secret's option.

    Returns:
        The secret, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read or is empty.
    """
    value, path = given.get(name), given.get(f"{name}_file")
    if value is not None and path is not None:
        message = f"set `{name}` or `{name}_file`, not both"
        raise ValueError(message)
    if path is None:
        return None if value is None else str(value).strip() or None
    try:
        read = Path(str(path)).read_text("utf-8").strip()
    except OSError as error:
        message = f"`{name}_file` {str(path)!r} cannot be read ({error.strerror or error})"
        raise ValueError(message) from error
    if not read:
        message = f"`{name}_file` {str(path)!r} is empty"
        raise ValueError(message)
    return read


def _flag(value: object, name: str) -> bool:
    """Read a boolean option (``true``/``false`` from the environment).

    Args:
        value: The raw value.
        name: The option, for the message.

    Returns:
        The flag.

    Raises:
        ValueError: It is not a boolean.
    """
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "on"}:
        return True
    if text in {"false", "0", "no", "off"}:
        return False
    message = f"`{name}` must be true or false"
    raise ValueError(message)


def _count(value: object, name: str, least: int) -> int:
    """Read a whole-number option.

    Args:
        value: The raw value.
        name: The option, for the message.
        least: Its smallest value.

    Returns:
        The number.

    Raises:
        ValueError: It is not a whole number of at least ``least``.
    """
    try:
        number = int(str(value).strip())
    except ValueError:
        number = least - 1
    if isinstance(value, bool) or number < least:
        message = f"`{name}` must be a whole number of at least {least}"
        raise ValueError(message)
    return number


def _seconds(value: object) -> float:
    """Read ``request_timeout``: a positive number of seconds.

    Args:
        value: The raw value.

    Returns:
        The number.

    Raises:
        ValueError: It is not a positive number.
    """
    try:
        number = float(str(value).strip())
    except ValueError:
        number = 0.0
    if isinstance(value, bool) or not math.isfinite(number) or number <= 0:
        message = "`request_timeout` must be a positive number of seconds"
        raise ValueError(message)
    return number
