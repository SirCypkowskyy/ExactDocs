"""Each option read from the settings, and refused when it is not valid."""

from collections.abc import Mapping
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from exactdocs.retrieval.constants._search_servers import (
    MONGODB_FALSE,
    MONGODB_NAME,
    MONGODB_TRUE,
    MONGODB_URL_SECRETS,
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
    if text in MONGODB_TRUE:
        return True
    if text in MONGODB_FALSE:
        return False
    message = f"{name} must be true or false (got {value!r})"
    raise ValueError(message)


def _secret_file(options: Mapping[str, object], name: str) -> str | None:
    """Read the file a ``*_file`` option names (a mounted secret), trimmed.

    Args:
        options: The options.
        name: The option.

    Returns:
        The file's text, or ``None`` when the option is unset.

    Raises:
        ValueError: The file cannot be read or is empty.
    """
    path = str(options.get(name) or "").strip()
    if not path:
        return None
    try:
        text = Path(path).expanduser().read_text("utf-8").strip()
    except OSError as error:
        message = f"{name} {path!r} cannot be read ({type(error).__name__})"
        raise ValueError(message) from error
    if not text:
        message = f"{name} {path!r} is empty"
        raise ValueError(message)
    return text


def read_url(options: Mapping[str, object]) -> str:
    """Read the connection string: ``url`` (no secret in it) or the file ``url_file`` names.

    Args:
        options: The options.

    Returns:
        The connection string.

    Raises:
        ValueError: Neither or both are set, it is not ``mongodb://`` / ``mongodb+srv://``, or
            ``url`` holds a password or another secret.
    """
    given = str(options.get("url") or "").strip()
    if bool(given) == bool(str(options.get("url_file") or "").strip()):
        message = (
            "set url (a connection string without a password) or url_file (a file holding the "
            "connection string), one of them"
        )
        raise ValueError(message)
    url = given or _secret_file(options, "url_file") or ""
    parts = urlsplit(url)
    if parts.scheme not in {"mongodb", "mongodb+srv"} or not parts.netloc.rpartition("@")[2]:
        message = "the connection string must be mongodb://host[:port] or mongodb+srv://host"
        raise ValueError(message)
    if given:
        userinfo = parts.netloc.rpartition("@")[0]
        names = [k.lower() for k, _ in parse_qsl(parts.query, keep_blank_values=True)]
        if ":" in userinfo or any(s in k for k in names for s in MONGODB_URL_SECRETS):
            message = (
                "url may not hold a password or another secret: set password (or "
                "password_file), or put the whole connection string in url_file"
            )
            raise ValueError(message)
    return url


def read_password(options: Mapping[str, object]) -> str | None:
    """Read the password from ``password`` (the environment) or the file ``password_file`` names.

    Args:
        options: The options.

    Returns:
        The password, or ``None`` when neither is set.

    Raises:
        ValueError: Both are set, or the file cannot be read or is empty.
    """
    given = str(options.get("password") or "").strip() or None
    from_file = _secret_file(options, "password_file")
    if given and from_file:
        message = "set password or password_file, not both"
        raise ValueError(message)
    return given or from_file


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


def read_name(options: Mapping[str, object], option: str, default: str) -> str:
    """Read the ``database`` or ``collection`` option.

    Args:
        options: The options.
        option: Which.
        default: Its value when unset.

    Returns:
        The name.

    Raises:
        ValueError: It is not letters, digits, ``_`` and ``-``.
    """
    value = str(options.get(option) or default).strip()
    if not MONGODB_NAME.fullmatch(value):
        message = f"{option} {value!r} must be 1 to 64 letters, digits, '_' and '-'"
        raise ValueError(message)
    return value
