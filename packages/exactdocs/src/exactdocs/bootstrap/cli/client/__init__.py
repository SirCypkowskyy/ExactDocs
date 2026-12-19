"""What the command line needs to be a client of the REST API: stored credentials and the client.

The client-side commands (``login``, and later the library and token commands) never open the
database: they go through ``ApiClient``, so they work against any instance. Nothing here imports
the container, the settings of the server or a domain.

Where the server and the token come from, strongest first: command-line flag, then
``EXACTDOCS_URL`` / ``EXACTDOCS_TOKEN``, then the config file (``EXACTDOCS_CLIENT_CONFIG``, else
``config.json`` in the platform config directory, mode 0600). The only host ever contacted is the
resolved server URL.
"""

from exactdocs.bootstrap.cli.client._api import ApiClient
from exactdocs.bootstrap.cli.client._api_error import ApiError
from exactdocs.bootstrap.cli.client._config import ClientConfig
from exactdocs.bootstrap.cli.client._credentials import forget, store
from exactdocs.bootstrap.cli.client._display import printable, printable_text
from exactdocs.bootstrap.cli.client._error import ClientError
from exactdocs.bootstrap.cli.client._settings import (
    config_path,
    machine_name,
    read_stored,
    resolve_url,
)
from exactdocs.bootstrap.cli.client._timeout import ClientTimeoutError
from exactdocs.bootstrap.cli.client._url import is_loopback_url, normalize_url

__all__ = [
    "ApiClient",
    "ApiError",
    "ClientConfig",
    "ClientError",
    "ClientTimeoutError",
    "config_path",
    "forget",
    "is_loopback_url",
    "machine_name",
    "normalize_url",
    "printable",
    "printable_text",
    "read_stored",
    "resolve_url",
    "store",
]
