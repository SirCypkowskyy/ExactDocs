"""Resolve outbound settings for the clients built at startup."""

import logging

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.network.outbound import describe
from exactdocs.bootstrap.settings import Settings
from exactdocs_kernel import OutboundNetwork

logger = logging.getLogger(__name__)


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


def log_outbound(settings: Settings) -> None:
    """Say at start how outbound connections leave, when a proxy or a CA bundle is configured.

    Args:
        settings: The runtime configuration.
    """
    network = outbound_network(settings)
    if network.proxied or network.ca_bundle is not None:
        logger.info("Outbound connections (#538): %s", describe(network))
