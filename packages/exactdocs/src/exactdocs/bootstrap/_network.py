"""Resolve outbound settings for the clients built at startup."""

from exactdocs.bootstrap.database import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs_kernel import OutboundNetwork


def outbound_network(settings: Settings) -> OutboundNetwork:
    """Resolve the outbound proxy, NO_PROXY and CA bundle every client is given (#538).

    Args:
        settings: The runtime configuration (``EXACTDOCS_HTTPS_PROXY``...) over the standard
            variables.

    Returns:
        The settings.

    Raises:
        StartupError: A proxy is not a usable URL, or the CA bundle cannot be read.
    """
    try:
        return settings.outbound()
    except ValueError as error:
        raise StartupError(str(error)) from None
