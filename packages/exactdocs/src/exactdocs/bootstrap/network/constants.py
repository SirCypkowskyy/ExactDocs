"""Outbound connections: the proxy and CA variables, default ports and proxy failures."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

OUTBOUND_OVERRIDES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "http_proxy": "EXACTDOCS_HTTP_PROXY",
        "https_proxy": "EXACTDOCS_HTTPS_PROXY",
        "no_proxy": "EXACTDOCS_NO_PROXY",
        "ca_bundle": "EXACTDOCS_CA_BUNDLE",
    }
)
"""The ``EXACTDOCS_`` variables that replace the standard outbound ones (#538), by the setting
they fill: the server reads them as settings, the CLI's client from its environment."""
DEFAULT_PORTS: Final[dict[str, int]] = {"http": 80, "https": 443}
"""The port each URL scheme implies, so ``https://x`` and ``https://x:443`` are one server."""
PROXY_FAILURE_MARKERS: Final[tuple[str, ...]] = ("the proxy ", "through the proxy ")
"""How the messages of ``exactdocs_kernel.proxy_failure`` read: an error saying either is the one
that names the proxy and the host."""
