"""What guards a sign-in: the throttle on failed attempts, and the safe way back."""

import ipaddress
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from exactdocs.identity.constants import (
    FIRST_WAIT,
    FORGET_FAILURES_AFTER,
    FREE_FAILURES,
    LONGEST_WAIT,
    MAX_RETURN_TO_LENGTH,
)
from exactdocs.identity.constants._models import _IPV6_NETWORK_BITS, _MAX_DOUBLINGS, _NAT64
from exactdocs.identity.models._accounts import Username


@dataclass(frozen=True, slots=True, kw_only=True)
class FailedSignIns:
    """The recent failed sign-ins of one client address or of one username.

    ``previous_at`` is the ``last_at`` before the latest attempt (``None`` when that attempt
    started the count), so the attempt can be taken back without moving the wait.
    """

    count: int
    """Failures counted so far."""
    last_at: datetime
    """When the latest failure was counted."""
    previous_at: datetime | None = None
    """``last_at`` before the latest failure; ``None`` when that failure started the count."""

    def is_forgotten(self, now: datetime) -> bool:
        """Whether no failure came for long enough that the count starts over.

        Args:
            now: The current time.

        Returns:
            ``True`` when ``FORGET_FAILURES_AFTER`` has passed since ``last_at``.
        """
        return now - self.last_at >= FORGET_FAILURES_AFTER

    def plus_one(self, now: datetime) -> FailedSignIns:
        """Return the record after one more failure at ``now``.

        Args:
            now: When the failure happened.

        Returns:
            The new record; a fresh count of one when the old one is forgotten.
        """
        if self.is_forgotten(now):
            return FailedSignIns(count=1, last_at=now)
        return FailedSignIns(count=self.count + 1, last_at=now, previous_at=self.last_at)

    def wait(self, now: datetime) -> timedelta:
        """How long the next attempt must wait from ``now``.

        Args:
            now: The current time.

        Returns:
            The wait; zero when the attempt may go ahead.
        """
        if self.count < FREE_FAILURES or self.is_forgotten(now):
            return timedelta(0)
        doublings = min(self.count - FREE_FAILURES, _MAX_DOUBLINGS)
        until = self.last_at + min(FIRST_WAIT * 2**doublings, LONGEST_WAIT)
        return max(until - now, timedelta(0))

    def refunded(self, charged_at: datetime) -> FailedSignIns | None:
        """Return the record with the attempt charged at ``charged_at`` taken back.

        When that attempt is still the latest, the record goes back to how it was before it
        (``None`` when it started the count), so a right password does not restart the wait.
        When a later attempt came since, only the count goes down.

        Args:
            charged_at: The ``last_at`` the attempt being taken back was charged with.

        Returns:
            The record without that attempt, or ``None`` when no failure is left.
        """
        if self.last_at == charged_at:
            if self.previous_at is None or self.count <= 1:
                return None
            return FailedSignIns(count=self.count - 1, last_at=self.previous_at)
        if self.count <= 1:
            return None
        return FailedSignIns(
            count=self.count - 1, last_at=self.last_at, previous_at=self.previous_at
        )


def known_sign_in_key(username: Username, address: str) -> str:
    """Return the key under which the throttle remembers that an address signed into a username.

    Args:
        username: The username signed into.
        address: The client's throttle key (``address_key``).

    Returns:
        ``<username>@address:...``.
    """
    return f"{username}@{address}"


def known_sign_ins_prefix(username: str) -> str:
    """Return what every remembered sign-in key of ``username`` starts with.

    ``address_key`` always starts with ``address:``, so every remembered sign-in of
    ``username`` starts with this, and forgetting by it never keeps one of them. It can only err
    the other way: a username that itself holds ``@address:`` (``Username`` allows one), say
    ``a@address:x``, starts with the prefix of ``a``, so forgetting ``a`` also forgets its
    remembered sign-ins. That account then becomes stricter (its attempts count against its
    username again), never more lenient. An account created by an operator cannot hold
    ``RESERVED_IN_USERNAME`` (``CreateUser`` refuses it), so it only matters for a first admin
    named that way, and the risk is too small to be worth a separate username column.

    Args:
        username: The (normalised) username.

    Returns:
        ``<username>@address:``.
    """
    return f"{username}@address:"


def address_key(client: str) -> str:
    """Return the throttle key of a client address.

    IPv4 counts per address, IPv6 per /64 (one client usually holds a whole /64, so counting per
    address would give it endless fresh counts). IPv4-mapped and NAT64 addresses count as the
    IPv4 client they carry. Anything else is used as it is.

    Args:
        client: The client address, as the transport reports it.

    Returns:
        ``address:<address or /64 network>``.
    """
    try:
        ip = ipaddress.ip_address(client)
    except ValueError:
        return f"address:{client}"
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:  # ::ffff:a.b.c.d is the IPv4 client a.b.c.d
            return f"address:{ip.ipv4_mapped}"
        if ip in _NAT64:  # 64:ff9b::a.b.c.d is the IPv4 client a.b.c.d
            return f"address:{ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)}"
        return f"address:{ipaddress.ip_network((ip, _IPV6_NETWORK_BITS), strict=False)}"
    return f"address:{ip}"


def safe_return_to(raw: str | None) -> str:
    """Return where to send the browser after an external sign-in: a same-origin path only.

    Anything else (an absolute URL, ``//host``, a backslash, a control character, the sign-in
    page itself) becomes ``/``, so the sign-in can never be used as an open redirect.

    Args:
        raw: The path the sign-in was started with, if any.

    Returns:
        ``raw`` when it is a path on this server, else ``/``.
    """
    if (
        not raw
        or not raw.startswith("/")
        or raw.startswith("//")
        or len(raw) > MAX_RETURN_TO_LENGTH
    ):
        return "/"
    if any(c == "\\" or unicodedata.category(c).startswith("C") for c in raw):
        return "/"
    parts = urlsplit(raw)
    if parts.scheme or parts.netloc or parts.path in {"/sign-in", "/setup"}:
        return "/"
    return raw
