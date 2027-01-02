"""Build what opens a GitHub App, and the reader of the one the settings name."""

import httpx2

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings._github_app import GitHubAppSettings
from exactdocs.identity.adapters.driven.github import github_api_url
from exactdocs.ingestion.adapters.driven.github_app import GitHubAppOpener, GitHubAppReader
from exactdocs_kernel import SystemClock


def app_opener(client: httpx2.AsyncClient) -> GitHubAppOpener:
    """Build what opens any app over one HTTP client.

    Args:
        client: Calls GitHub.

    Returns:
        The opener.
    """
    return GitHubAppOpener(client=client, api_url_of=_api_url, clock=SystemClock())


def _api_url(base_url: str) -> str:
    """Say where the API of a GitHub is.

    Args:
        base_url: The address of its repositories.

    Returns:
        The API's address, without a trailing slash.
    """
    return github_api_url(base_url, None)


def configured_app(config: GitHubAppSettings, opener: GitHubAppOpener) -> GitHubAppReader:
    """Build the reader of the configured app; reads its key, opens no connection.

    Args:
        config: The app's settings.
        opener: Builds the reader of an app.

    Returns:
        The reader.

    Raises:
        StartupError: The private key cannot be read; names the setting, never its value.
    """
    variable = "EXACTDOCS_GITHUB_APP__PRIVATE_KEY"
    if config.private_key is None:
        variable += "_FILE"
    try:
        return opener.open(
            base_url=config.base_url.rstrip("/"),
            client_id=config.client_id,
            key=_pem(config),
            api_url=github_api_url(config.base_url, config.api_url),
        )
    except OSError as error:
        message = f"{variable} names a file that cannot be read ({error.strerror})"
        raise StartupError(message) from None
    except ValueError as error:
        message = f"{variable} is unusable: {error}"
        raise StartupError(message) from None


def _pem(config: GitHubAppSettings) -> str:
    """Read the private key's text from where the settings say.

    Args:
        config: The app's settings.

    Returns:
        The text (``UnicodeDecodeError``, a ``ValueError``, for a file that is not text).
    """
    if config.private_key is not None:
        return config.private_key.get_secret_value()
    return config.private_key_file.read_text("utf-8") if config.private_key_file else ""
