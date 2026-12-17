"""Read the local config and resolve server and machine names."""

import json
import os
import socket
import sys
from collections.abc import Mapping
from pathlib import Path

from platformdirs import user_config_path

from exactdocs.bootstrap.cli.client._error import ClientError
from exactdocs.bootstrap.cli.client._url import normalize_url
from exactdocs.bootstrap.cli.constants import (
    CONFIG_FILE_VARIABLE,
    MAX_TOKEN_NAME_LENGTH,
    URL_VARIABLE,
)


def config_path(env: Mapping[str, str] = os.environ) -> Path:
    """Return the credentials file: ``EXACTDOCS_CLIENT_CONFIG`` or the user config dir's file.

    Args:
        env: The environment to read ``EXACTDOCS_CLIENT_CONFIG`` from.

    Returns:
        The file's path (it may not exist).
    """
    if override := env.get(CONFIG_FILE_VARIABLE):
        return Path(override)
    return user_config_path("exactdocs", appauthor=False) / "config.json"


def machine_name() -> str:
    """Return the default token name: this machine's hostname.

    Returns:
        The hostname, cut to ``MAX_TOKEN_NAME_LENGTH`` (``exactdocs-cli`` when there is none).
    """
    return (socket.gethostname() or "exactdocs-cli")[:MAX_TOKEN_NAME_LENGTH]


def resolve_url(*, url: str | None = None, env: Mapping[str, str] = os.environ) -> str:
    """Return the server for a command that signs in with a password (no stored token needed).

    Args:
        url: The ``--url`` flag, if given.
        env: The environment, for ``EXACTDOCS_URL`` and the config file.

    Returns:
        The normalized URL: the flag's, else the environment's, else the stored one.

    Raises:
        ClientError: No server is configured.
    """
    chosen = url or env.get(URL_VARIABLE) or read_stored(config_path(env)).get("url")
    if not chosen:
        message = "no server configured; run `exactdocs login <url>` or set EXACTDOCS_URL"
        raise ClientError(message)
    return normalize_url(chosen)


def read_stored(path: Path) -> dict[str, str]:
    """Read the config file; a missing one is empty, an unreadable one is an error.

    Args:
        path: The config file.

    Returns:
        Its text entries (``url``, ``token``); empty when the file does not exist.

    Raises:
        ClientError: The file cannot be read or is not a JSON object.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if os.name == "posix" and path.stat().st_mode & 0o077:
            sys.stderr.write(f"exactdocs: warning: {path} is readable by others; run chmod 600\n")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        message = f"cannot read {path} ({exc.__class__.__name__}); fix it or run `exactdocs login`"
        raise ClientError(message) from None
    if not isinstance(data, dict):
        message = f"{path} is not a config file; remove it and run `exactdocs login`"
        raise ClientError(message)
    return {k: v for k, v in data.items() if isinstance(v, str)}
