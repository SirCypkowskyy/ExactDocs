"""Checking the ``[index_backends.lancedb]`` options."""

from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from exactdocs.retrieval.adapters.driven.lancedb_index._database import LanceDBSettings
from exactdocs.retrieval.constants._embedded import (
    LANCEDB_DEFAULT_PREFIX,
    LANCEDB_FALSE,
    LANCEDB_LOCAL_SCHEMES,
    LANCEDB_LOCK_TIMEOUT_SECONDS,
    LANCEDB_OPTIONS,
    LANCEDB_PREFIX,
    LANCEDB_READ_CONSISTENCY_SECONDS,
    LANCEDB_SECRET_OPTION_PARTS,
    LANCEDB_TRUE,
)


def _switch(options: Mapping[str, object], name: str) -> bool:
    """Read a true/false option (a TOML boolean, or a string from the environment).

    Args:
        options: The options.
        name: The option.

    Returns:
        Its value; false when unset.

    Raises:
        ValueError: It is neither true nor false.
    """
    value = options.get(name, False)
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in LANCEDB_TRUE | LANCEDB_FALSE:
        return text in LANCEDB_TRUE
    message = f"{name} must be true or false (got {value!r})"
    raise ValueError(message)


def _seconds(options: Mapping[str, object], name: str, default: float) -> float:
    """Read a number of seconds (0 or more).

    Args:
        options: The options.
        name: The option.
        default: Its value when unset.

    Returns:
        The seconds.

    Raises:
        ValueError: It is not a number, or it is negative.
    """
    value = options.get(name, default)
    try:
        seconds = float(str(value))
    except ValueError:
        seconds = -1.0
    if isinstance(value, bool) or not seconds >= 0:
        message = f"{name} must be a number of seconds, 0 or more (got {value!r})"
        raise ValueError(message)
    return seconds


def _storage_options(options: Mapping[str, object]) -> dict[str, str]:
    """Read LanceDB's storage options, refusing credentials.

    Args:
        options: The options.

    Returns:
        The storage options, as strings.

    Raises:
        TypeError: They are not a table.
        ValueError: One names a credential.
    """
    value = options.get("storage_options", {})
    if not isinstance(value, Mapping):
        message = "storage_options must be a table of names and values"
        raise TypeError(message)
    found = sorted(
        str(k) for k in value if any(p in str(k).lower() for p in LANCEDB_SECRET_OPTION_PARTS)
    )
    if found:
        message = (
            f"storage_options may not hold credentials ({', '.join(found)}): set the object "
            "store's own environment variables instead (AWS_ACCESS_KEY_ID and "
            "AWS_SECRET_ACCESS_KEY, GOOGLE_APPLICATION_CREDENTIALS, AZURE_STORAGE_ACCOUNT_KEY...)"
        )
        raise ValueError(message)
    return {str(k): str(v) for k, v in value.items()}


def lancedb_settings(options: Mapping[str, object]) -> LanceDBSettings:
    """Check the ``[index_backends.lancedb]`` options.

    Args:
        options: The options.

    Returns:
        The settings.

    Raises:
        ValueError: An option is unknown, missing or invalid, or an object-store URI is given
            without ``single_writer = true``.
    """
    unknown = sorted(set(options) - LANCEDB_OPTIONS)
    if unknown:
        message = (
            f"unknown option(s) {', '.join(unknown)} (known: {', '.join(sorted(LANCEDB_OPTIONS))})"
        )
        raise ValueError(message)
    uri = str(options.get("uri", "")).strip()
    if not uri:
        message = "uri is required: a local directory (/var/lib/exactdocs/lancedb) or s3://..."
        raise ValueError(message)
    prefix = str(options.get("table_prefix", LANCEDB_DEFAULT_PREFIX))
    if not LANCEDB_PREFIX.fullmatch(prefix):
        message = f"table_prefix must be lower-case letters, digits and _ (got {prefix!r})"
        raise ValueError(message)
    single_writer = _switch(options, "single_writer")
    parts = urlsplit(uri)
    scheme = parts.scheme.lower()
    if parts.query or parts.username or parts.password:
        message = (
            "uri may not carry credentials or parameters (user info, ?...): set the object "
            "store's own environment variables and storage_options instead"
        )
        raise ValueError(message)
    local = None
    if scheme in LANCEDB_LOCAL_SCHEMES:
        local = Path(uri.removeprefix("file://")).expanduser()
        if not local.is_absolute():
            message = f"uri must be an absolute directory or an object-store URI (got {uri!r})"
            raise ValueError(message)
        uri = str(local)
    elif not single_writer:
        message = (
            f"uri {scheme}://... is an object store, where ExactDocs cannot lock writes across "
            "processes, and two processes writing at once leave duplicate entries. Set "
            "single_writer = true if exactly one ExactDocs process writes it (no replicas, and "
            "`exactdocs index rebuild` only while the server is stopped); otherwise use a local "
            "directory (writers there take turns) or a server backend"
        )
        raise ValueError(message)
    timeout = _seconds(options, "lock_timeout_seconds", LANCEDB_LOCK_TIMEOUT_SECONDS)
    if timeout <= 0:
        message = "lock_timeout_seconds must be more than 0"
        raise ValueError(message)
    return LanceDBSettings(
        uri=uri,
        local=local,
        prefix=prefix,
        storage_options=_storage_options(options),
        single_writer=single_writer,
        read_consistency=_seconds(
            options, "read_consistency_seconds", LANCEDB_READ_CONSISTENCY_SECONDS
        ),
        lock_timeout=timeout,
    )
