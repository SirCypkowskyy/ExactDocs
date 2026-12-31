"""Build the GitHub App private repositories are read with, when one is configured."""

import httpx2

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.network.outbound import routed_transport
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.settings._github_app import GitHubAppSettings
from exactdocs.identity.adapters.driven.github import github_api_url
from exactdocs.ingestion.adapters.driven.github_app import (
    GitHubAppApi,
    GitHubAppReader,
    read_private_key,
)
from exactdocs.ingestion.constants import API_TIMEOUT
from exactdocs_kernel import SystemClock


def wire_github_app(settings: Settings) -> GitHubAppReader | None:
    """Build the instance's GitHub App; opens no connection.

    Args:
        settings: The instance's settings: ``github_app`` and the outbound proxy and CA.

    Returns:
        The app, whose HTTP client ``running()`` closes; ``None`` when none is configured.

    Raises:
        StartupError: Its private key cannot be read; names the setting, never its value.
    """
    config = settings.github_app
    if config is None:
        return None
    variable = "EXACTDOCS_GITHUB_APP__PRIVATE_KEY"
    if config.private_key is None:
        variable += "_FILE"
    try:
        key = read_private_key(_pem(config))
    except OSError as error:
        message = f"{variable} names a file that cannot be read ({error.strerror})"
        raise StartupError(message) from None
    except ValueError as error:
        message = f"{variable} is unusable: {error}"
        raise StartupError(message) from None
    return GitHubAppReader(
        api=GitHubAppApi(
            client=httpx2.AsyncClient(
                timeout=API_TIMEOUT,
                transport=routed_transport(outbound_network(settings.outbound)),
                follow_redirects=False,
                trust_env=False,
            ),
            api_url=github_api_url(config.base_url, config.api_url),
            client_id=config.client_id,
            key=key,
            clock=SystemClock(),
        ),
        base_url=config.base_url.rstrip("/"),
    )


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
