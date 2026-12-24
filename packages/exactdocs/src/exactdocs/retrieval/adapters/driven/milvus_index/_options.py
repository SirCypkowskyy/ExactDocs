"""Checking the ``[index_backends.milvus]`` options."""

import importlib.util
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_COLLECTION_NAME,
    MILVUS_CONSISTENCY_LEVELS,
    MILVUS_DEFAULT_COLLECTION,
    MILVUS_DEFAULT_CONSISTENCY,
    MILVUS_DEFAULT_TIMEOUT_SECONDS,
    MILVUS_LITE_SUFFIX,
    MILVUS_OPTIONS,
    MILVUS_SERVER_SCHEMES,
)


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


def flag(options: Mapping[str, object], name: str, *, default: bool) -> bool:
    """Read a true/false option (the environment gives it as text).

    Args:
        options: The options.
        name: The option.
        default: Its value when unset.

    Returns:
        The value.

    Raises:
        ValueError: It is neither true nor false.
    """
    value = options.get(name)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "on"}:
        return True
    if text in {"false", "0", "no", "off"}:
        return False
    message = f"{name} must be true or false (got {value!r})"
    raise ValueError(message)


def _uri(options: Mapping[str, object]) -> str:
    """Read the ``uri`` option: a server's URI, or a Milvus Lite ``.db`` path made absolute.

    Args:
        options: The options.

    Returns:
        The URI.

    Raises:
        ValueError: It is missing, or a local path that does not end in ``.db``, or Milvus Lite
            is not installed for one.
    """
    raw = str(options.get("uri") or "").strip()
    if not raw:
        message = (
            "uri is required: a Milvus server (http://host:19530), Zilliz Cloud (https://...) "
            "or a Milvus Lite directory (/path/exactdocs.db)"
        )
        raise ValueError(message)
    if raw.startswith(MILVUS_SERVER_SCHEMES):
        return raw.rstrip("/")
    if not raw.endswith(MILVUS_LITE_SUFFIX):
        message = (
            f"uri {raw!r} is neither a server (http://, https://) nor a Milvus Lite path "
            f"ending in {MILVUS_LITE_SUFFIX}"
        )
        raise ValueError(message)
    if importlib.util.find_spec("milvus_lite") is None:
        message = (
            "a Milvus Lite uri needs the milvus-lite extra: pip install 'exactdocs[milvus-lite]'"
        )
        raise ValueError(message)
    return str(Path(raw).expanduser().resolve())


def backend_options(options: Mapping[str, object]) -> dict[str, Any]:
    """Check the ``[index_backends.milvus]`` options and turn them into the backend's fields.

    Args:
        options: The options.

    Returns:
        The backend's keyword arguments.

    Raises:
        ValueError: An option is unknown or invalid.
    """
    unknown = sorted(set(options) - MILVUS_OPTIONS)
    if unknown:
        known = ", ".join(sorted(MILVUS_OPTIONS))
        message = f"unknown option(s) {', '.join(unknown)} (known: {known})"
        raise ValueError(message)
    uri = _uri(options)
    collection = str(options.get("collection") or MILVUS_DEFAULT_COLLECTION).strip()
    if not MILVUS_COLLECTION_NAME.fullmatch(collection):
        message = (
            f"collection {collection!r} must be letters, digits and _ (not starting with a "
            "digit), at most 200 characters"
        )
        raise ValueError(message)
    token = _token(options)
    if token and not uri.startswith(MILVUS_SERVER_SCHEMES):
        message = "token is for a Milvus server or Zilliz Cloud: Milvus Lite (a .db path) has none"
        raise ValueError(message)
    try:
        timeout = float(str(options.get("timeout", MILVUS_DEFAULT_TIMEOUT_SECONDS)))
    except ValueError as error:
        message = f"timeout must be a number of seconds (got {options.get('timeout')!r})"
        raise ValueError(message) from error
    if not timeout > 0:
        message = f"timeout must be more than 0 seconds (got {timeout:g})"
        raise ValueError(message)
    raw_level = str(options.get("consistency_level") or MILVUS_DEFAULT_CONSISTENCY).strip()
    level = next((c for c in MILVUS_CONSISTENCY_LEVELS if c.lower() == raw_level.lower()), None)
    if level is None:
        known = ", ".join(sorted(MILVUS_CONSISTENCY_LEVELS))
        message = f"consistency_level {raw_level!r} is not one of {known}"
        raise ValueError(message)
    db_name = str(options.get("db_name") or "").strip() or None
    return {
        "uri": uri,
        "token": token,
        "db_name": db_name,
        "collection": collection,
        "timeout": timeout,
        "consistency_level": level,
    }
