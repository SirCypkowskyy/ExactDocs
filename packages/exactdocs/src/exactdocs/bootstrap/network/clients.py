"""Resolve outbound settings for the clients built at startup."""

from functools import partial

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.network.outbound import routed_transport
from exactdocs.bootstrap.serving.release_check import ReleaseCheck
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import StartupError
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


def release_check(settings: Settings, engine: AsyncEngine) -> ReleaseCheck:
    """Apply the outbound policy to the optional release check.

    Args:
        settings: Release and proxy settings.
        engine: Stores the operator's choice and the last check.

    Returns:
        The check, ready to start with the worker.
    """
    return ReleaseCheck(
        engine=engine,
        configured=settings.update_check,
        transport=partial(routed_transport, outbound_network(settings)),
    )
