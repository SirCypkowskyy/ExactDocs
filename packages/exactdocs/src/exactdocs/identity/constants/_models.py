"""Constants of the identity models: usernames, tokens, sessions and the sign-in throttle."""

import ipaddress
from datetime import timedelta
from typing import Final

MAX_USERNAME_LENGTH: Final[int] = 64
"""Longest username, in characters."""
RESERVED_IN_USERNAME: Final[str] = "@address:"
"""Not allowed in the username of an account an operator creates: the sign-in throttle keeps an
address's remembered sign-ins under ``<username>@address:...``, so such a name would share keys
with another account's (see ``known_sign_ins_prefix``).
"""
MAX_TOKEN_NAME_LENGTH: Final[int] = 64
"""Longest name of an API token, in characters."""
VALUE_PREFIX: Final[str] = "exd_"
"""Recognizable, so secret scanners and humans can spot a leaked token."""
PREFIX_SHOWN: Final[int] = len(VALUE_PREFIX) + 4
"""The part of a token kept readable, to tell tokens apart."""
IDLE_TIMEOUT: Final[timedelta] = timedelta(days=7)
"""A session unused for this long ends."""
ABSOLUTE_TIMEOUT: Final[timedelta] = timedelta(days=30)
"""No session lives longer than this, however busy."""
FREE_FAILURES: Final[int] = 5
"""Sign-in throttle, counted apart per client address and per username: this many failures are free,
then each one more doubles the wait before the next attempt, from FIRST_WAIT up to LONGEST_WAIT.
Failures are forgotten once none came for FORGET_FAILURES_AFTER.
"""
FIRST_WAIT: Final[timedelta] = timedelta(seconds=5)
"""Wait imposed after the first sign-in failures beyond the free ones; it doubles with each failure.
"""
LONGEST_WAIT: Final[timedelta] = timedelta(minutes=15)
"""The wait between sign-in attempts never grows beyond this."""
FORGET_FAILURES_AFTER: Final[timedelta] = timedelta(hours=1)
"""Failed sign-ins older than this no longer count."""
REMEMBER_SIGN_INS_FOR: Final[timedelta] = timedelta(days=30)
"""An address that signed into a username is remembered this long after its last success: from
there, that username's own count does not apply (its address count still does), so failures
others cause for the username cannot lock its owner out of a machine they already use.
"""
_IPV6_NETWORK_BITS: Final[int] = 64
"""One IPv6 client usually holds a whole /64."""
_NAT64: Final[ipaddress.IPv6Network] = ipaddress.IPv6Network("64:ff9b::/96")
"""NAT64 (RFC 6052 well-known prefix) puts the IPv4 client in the last 32 bits, so every IPv4 client
reached through it would share one /64.
"""
_MAX_DOUBLINGS: Final[int] = 8
"""FIRST_WAIT * 2**8 is past LONGEST_WAIT; also keeps the arithmetic small."""
SIGN_IN_ATTEMPT_LIFETIME: Final[timedelta] = timedelta(minutes=10)
"""An external sign-in must come back from the identity provider within this long after it
started; a later callback is refused, and the attempt's row is pruned."""
MAX_RETURN_TO_LENGTH: Final[int] = 2048
"""Longest path an external sign-in may return to; a longer one becomes ``/``."""
PROVIDER_NAME_PATTERN: Final[str] = r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$"
"""A sign-in provider's name: lower-case letters, digits and inner hyphens, at most 32 characters.
It appears in URLs (``/api/v1/auth/<name>/...``) and in the ``<username>@<name>`` fallback."""

ACCESS_PROVIDER: Final[str] = "cloudflare-access"
"""The provider name an account created by Cloudflare Access is linked under (the users page shows
it, and ``<email>@cloudflare-access`` is its fallback username)."""
ACCESS_DISPLAY_NAME: Final[str] = "Cloudflare Access"
"""What Account settings call the identity an account created by Cloudflare Access is linked to."""
ACCESS_CERTS_PATH: Final[str] = "/cdn-cgi/access/certs"
"""Where a Cloudflare Access team publishes the keys its application tokens are signed with."""
ACCESS_LOGOUT_PATH: Final[str] = "/cdn-cgi/access/logout"
"""Where a browser signs out of Cloudflare Access (its session cookie for the team is cleared)."""

TEXT_SCALES: Final[tuple[int, ...]] = (90, 100, 110, 125, 150)
"""The text sizes the interface offers, in percent of its default size (#487); the same as
``models.TextScale``, which types them."""

GITHUB_ORG_PATTERN: Final[str] = r"[A-Za-z0-9][A-Za-z0-9-]*"
"""A GitHub organization's login, as a role rule names it."""

GITHUB_TEAM_PATTERN: Final[str] = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_-]*"
"""A GitHub team as ``org/team-slug``, as a role rule names it."""

ROLE_RULES_ACTION: Final[str] = "manages role rules"
"""What only an operator does with role rules (#577), for the refusal."""

DEFAULT_LIBRARY_ROLE_RULE: Final[str] = "config:default_library_role"
"""The ID of the read-only rule ``[auth].default_library_role`` shows as."""
