"""``NO_PROXY`` entries: which hosts one matches, and how it is written for other programs."""

import ipaddress

from exactdocs_kernel.network._addresses import address_of

type _Network = ipaddress.IPv4Network | ipaddress.IPv6Network
"""An IP range of either family."""


def _split_port(entry: str) -> tuple[str, int | None]:
    """Split ``host:port`` (``[v6]:port``) into the host and the port.

    Args:
        entry: A ``NO_PROXY`` entry.

    Returns:
        The host part and the port, ``None`` when the entry names none.
    """
    if entry.startswith("["):
        host, _, rest = entry[1:].partition("]")
        port = rest.removeprefix(":")
        return host, int(port) if port.isdigit() else None
    if entry.count(":") == 1:
        host, _, port = entry.partition(":")
        if port.isdigit():
            return host, int(port)
    return entry, None


def _network(pattern: str) -> _Network | None:
    """Read an entry as an IP address or CIDR range.

    Args:
        pattern: The entry without its port.

    Returns:
        The range (a single address is a range of one), or ``None`` for a name.
    """
    try:
        return ipaddress.ip_network(pattern, strict=False)
    except ValueError:
        return None


def entry_matches(entry: str, host: str, port: int | None) -> bool:
    """Whether one ``NO_PROXY`` entry matches a host.

    Args:
        entry: The entry, lower case.
        host: The host, lower case, no brackets or trailing dot.
        port: The port connected to.

    Returns:
        True when the host (and port, if the entry names one) is reached directly.
    """
    if entry == "*":
        return True
    pattern, wanted = _split_port(entry)
    if wanted is not None and wanted != port:
        return False
    network = _network(pattern)
    if network is not None:
        address = address_of(host)
        return address is not None and address.version == network.version and address in network
    domain = pattern.removeprefix("*").removeprefix(".").rstrip(".")
    return bool(domain) and (host == domain or host.endswith(f".{domain}"))


def published_entry(entry: str) -> str:
    """Write a ``NO_PROXY`` entry the way every client reads it alike.

    Args:
        entry: The entry.

    Returns:
        A domain without its leading ``*.`` or ``.``; anything else unchanged.
    """
    if entry == "*" or _network(_split_port(entry)[0]) is not None:
        return entry
    return entry.removeprefix("*").removeprefix(".") or entry
