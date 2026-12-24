"""The ``[index_backends.azure_search]`` options, each read and checked."""

from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_FALSE,
    AZURE_SEARCH_SEMANTIC_NAME,
    AZURE_SEARCH_TRUE,
    AZURE_SEARCH_VECTOR_SEARCH,
)


def read_switch(options: Mapping[str, object], name: str, *, default: bool) -> bool:
    """Read an on/off option (TOML booleans, or text from the environment).

    Args:
        options: The options.
        name: The option.
        default: Its value when unset.

    Returns:
        Its value.

    Raises:
        ValueError: It is neither.
    """
    value = options.get(name, default)
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in AZURE_SEARCH_TRUE:
        return True
    if text in AZURE_SEARCH_FALSE:
        return False
    message = f"{name} must be true or false (got {value!r})"
    raise ValueError(message)


def read_seconds(options: Mapping[str, object], name: str, default: int) -> int:
    """Read a whole number of seconds.

    Args:
        options: The options.
        name: The option.
        default: Its value when unset.

    Returns:
        The seconds.

    Raises:
        ValueError: It is not a positive whole number.
    """
    try:
        seconds = int(str(options.get(name, default)).strip())
    except ValueError:
        seconds = 0
    if seconds < 1:
        message = f"{name} must be a whole number of seconds (got {options.get(name)!r})"
        raise ValueError(message)
    return seconds


def read_text(options: Mapping[str, object], name: str) -> str | None:
    """Read a text option, trimmed.

    Args:
        options: The options.
        name: The option.

    Returns:
        The text, or ``None`` when unset or blank.
    """
    return str(options.get(name) or "").strip() or None


def read_api_key(options: Mapping[str, object]) -> str | None:
    """Read the API key from ``api_key`` (the environment) or the file ``api_key_file`` names.

    Args:
        options: The options.

    Returns:
        The key, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read or is empty.
    """
    given = read_text(options, "api_key")
    path = read_text(options, "api_key_file")
    if given and path:
        message = "set api_key or api_key_file, not both"
        raise ValueError(message)
    if path is None:
        return given
    try:
        key = Path(path).expanduser().read_text("utf-8").strip()
    except OSError as error:
        message = f"api_key_file {path!r} cannot be read ({type(error).__name__})"
        raise ValueError(message) from error
    if not key:
        message = f"api_key_file {path!r} is empty"
        raise ValueError(message)
    return key


def read_endpoint(options: Mapping[str, object]) -> str:
    """Read the service's endpoint.

    Args:
        options: The options.

    Returns:
        ``https://<host>``, without a trailing slash.

    Raises:
        ValueError: It is missing, not HTTPS, or holds a path, a query or credentials.
    """
    endpoint = (read_text(options, "endpoint") or "").rstrip("/")
    parts = urlsplit(endpoint)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        message = "endpoint must be the service's URL, https://<service>.search.windows.net"
        raise ValueError(message)
    if parts.path or parts.query or parts.fragment:
        message = "endpoint must be the service's URL alone (no path or query)"
        raise ValueError(message)
    return endpoint


def read_vector_search(options: Mapping[str, object]) -> bool:
    """Read ``vector_search``.

    Args:
        options: The options.

    Returns:
        Whether it is ``exact``.

    Raises:
        ValueError: It is neither ``approximate`` nor ``exact``.
    """
    search = (read_text(options, "vector_search") or "approximate").lower()
    if search not in AZURE_SEARCH_VECTOR_SEARCH:
        message = f"vector_search must be approximate or exact (got {search!r})"
        raise ValueError(message)
    return search == "exact"


def read_semantic(options: Mapping[str, object], *, hybrid: bool) -> str | None:
    """Read ``semantic_configuration``.

    Args:
        options: The options.
        hybrid: Whether ``hybrid`` is on (the semantic ranker reranks native hybrid answers).

    Returns:
        The semantic configuration's name, or ``None`` when unset.

    Raises:
        ValueError: It is not a valid name, or ``hybrid`` is off.
    """
    name = read_text(options, "semantic_configuration")
    if name is None:
        return None
    if not AZURE_SEARCH_SEMANTIC_NAME.fullmatch(name):
        message = (
            f"semantic_configuration {name!r} must be 1 to 128 letters, digits, _ and -, "
            "starting with a letter or digit"
        )
        raise ValueError(message)
    if not hybrid:
        message = "semantic_configuration reranks native hybrid searches: it needs hybrid = true"
        raise ValueError(message)
    return name
