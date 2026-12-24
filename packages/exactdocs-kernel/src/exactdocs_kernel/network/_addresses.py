"""IP addresses: which are public, and which never go through a proxy."""

import ipaddress

from exactdocs_kernel.constants import (
    _ALWAYS_DIRECT_NAMES,
    _ALWAYS_DIRECT_SUFFIX,
    _IPV4_COMPATIBLE,
    _NAT64,
)

type _Address = ipaddress.IPv4Address | ipaddress.IPv6Address
"""An IP address of either family."""


def address_of(host: str) -> _Address | None:
    """Read a host as an IP address; an IPv4-mapped IPv6 address as its IPv4 address.

    Args:
        host: The host (no brackets).

    Returns:
        The address, or ``None`` for a name.
    """
    try:
        address = ipaddress.ip_address(host.partition("%")[0])
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def is_public_address(text: str) -> bool:
    """Whether an IP address is on the public internet: an import over MCP may reach it (#613).

    Refused: loopback, private, shared (``100.64.0.0/10``), link-local (the cloud metadata
    endpoints), unique-local, unspecified, multicast and reserved addresses. An IPv4-mapped,
    NAT64 (``64:ff9b::/96``) or IPv4-compatible (``::/96``) IPv6 address counts as the IPv4
    address it carries.

    Args:
        text: The address, as ``getaddrinfo`` gives it.

    Returns:
        True when it is a global unicast address; False for any other address or a name.
    """
    address = address_of(text)
    if isinstance(address, ipaddress.IPv6Address) and (
        address in _NAT64 or address in _IPV4_COMPATIBLE
    ):
        address = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    return address is not None and address.is_global and not address.is_multicast


def always_direct(host: str) -> bool:
    """Whether a host is never proxied: this machine, link-local, or the metadata server.

    Args:
        host: The host, lower case, no brackets or trailing dot.

    Returns:
        True when it is.
    """
    if host in _ALWAYS_DIRECT_NAMES or host.endswith(_ALWAYS_DIRECT_SUFFIX):
        return True
    address = address_of(host)
    return address is not None and (
        address.is_loopback or address.is_link_local or address.is_unspecified
    )
