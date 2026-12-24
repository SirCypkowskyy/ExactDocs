"""Checking the ``[index_backends.qdrant]`` options."""

from collections.abc import Mapping
from pathlib import Path

from exactdocs.retrieval.constants._vector_databases import QDRANT_FALSE, QDRANT_TRUE


def switch(options: Mapping[str, object], name: str) -> bool:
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
    if text in QDRANT_TRUE:
        return True
    if text in QDRANT_FALSE:
        return False
    message = f"{name} must be true or false (got {value!r})"
    raise ValueError(message)


def api_key_of(options: Mapping[str, object]) -> str | None:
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
