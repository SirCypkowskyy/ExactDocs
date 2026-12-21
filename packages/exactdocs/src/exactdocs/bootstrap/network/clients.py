"""Resolve outbound settings for the clients built at startup."""

from collections.abc import Callable

from exactdocs.bootstrap.errors import StartupError
from exactdocs_kernel import OutboundNetwork


def outbound_network(resolve: Callable[[], OutboundNetwork]) -> OutboundNetwork:
    """Resolve the outbound proxy, NO_PROXY and CA bundle every client is given (#538).

    Takes the resolution rather than the settings: ``settings`` imports ``outbound`` to make
    it, so this package names no settings (#922).

    Args:
        resolve: ``Settings.outbound``: the runtime configuration (``EXACTDOCS_HTTPS_PROXY``...)
            over the standard variables.

    Returns:
        The settings.

    Raises:
        StartupError: A proxy is not a usable URL, or the CA bundle cannot be read.
    """
    try:
        return resolve()
    except ValueError as error:
        raise StartupError(str(error)) from None
