"""The configuration on disk: the default data directory and the settings file."""

import tomllib
from pathlib import Path
from typing import Any, Literal

from platformdirs import user_data_path
from pydantic_settings import SettingsError

from exactdocs.bootstrap.constants import (
    INDEX_BACKEND_SECRET_SUFFIXES,
    SECRETS_REFUSED_IN_FILE,
    SETTINGS_FILE_VARIABLE,
)


def default_data_dir() -> Path:
    """Return the platform's user-data directory for ExactDocs.

    Returns:
        The directory (not created here).
    """
    return user_data_path("exactdocs", appauthor=False)


def read_config_file(path: Path) -> dict[str, Any]:
    """Read the TOML configuration file, refusing secrets in it.

    Args:
        path: ``EXACTDOCS_CONFIG_FILE``.

    Returns:
        Its settings, as nested tables.

    Raises:
        SettingsError: The file cannot be read, is not TOML, or holds a key or a secret.
    """
    try:
        data = tomllib.loads(path.read_text("utf-8"))
    except OSError as error:
        message = f"{SETTINGS_FILE_VARIABLE} names {path}, which cannot be read ({error.strerror})"
        raise SettingsError(message) from None
    except tomllib.TOMLDecodeError as error:
        message = f"{SETTINGS_FILE_VARIABLE}: {path} is not valid TOML ({error})"
        raise SettingsError(message) from None
    found = sorted(SECRETS_REFUSED_IN_FILE & data.keys())
    found += _secrets_in(data, "ai", "api_key")
    found += _secrets_in(data, "auth", "client_secret")
    app = data.get("github_app", {})
    if isinstance(app, dict) and "private_key" in app:
        found.append("github_app.private_key")
    # [index_backends.<name>] options that look like keys, tokens or passwords; *_file names a file
    tables = data.get("index_backends", {})
    if isinstance(tables, dict):
        found += [
            f"index_backends.{name}.{option}"
            for name, options in tables.items()
            if isinstance(options, dict)
            for option in options
            if not option.lower().endswith("_file")
            and option.lower().endswith(INDEX_BACKEND_SECRET_SUFFIXES)
        ]
    if found:
        message = (
            f"{path} holds secrets ({', '.join(found)}): keep keys out of the configuration file; "
            "use api_key_file / client_secret_file / private_key_file (or an index backend's "
            "*_file option) or the environment (EXACTDOCS_AI__PROVIDERS__<NAME>__API_KEY, "
            "EXACTDOCS_AUTH__PROVIDERS__<NAME>__CLIENT_SECRET, EXACTDOCS_GITHUB_APP__PRIVATE_KEY, "
            "EXACTDOCS_INDEX_BACKENDS__<NAME>__<OPTION>)"
        )
        raise SettingsError(message)
    return data


def _secrets_in(data: dict[str, Any], section: Literal["ai", "auth"], secret: str) -> list[str]:
    """Return where the file's ``[<section>.providers.<name>]`` tables hold ``secret``.

    Args:
        data: The parsed file.
        section: The top-level table whose providers are searched.
        secret: The field that must not be in the file.

    Returns:
        The dotted paths of the secrets found.
    """
    table = data.get(section, {})
    providers = table.get("providers", {}) if isinstance(table, dict) else {}
    if not isinstance(providers, dict):
        return []
    return [
        f"{section}.providers.{name}.{secret}"
        for name, entry in providers.items()
        if isinstance(entry, dict) and secret in entry
    ]
