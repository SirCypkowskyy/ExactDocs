"""Constants of the identity use cases."""

from datetime import timedelta
from typing import Final

SIGN_IN_SECRET_BYTES: Final[int] = 32
"""256 bits for each secret of an external sign-in attempt: the browser binding, ``state`` and
``nonce``."""
CODE_VERIFIER_BYTES: Final[int] = 48
"""The PKCE code verifier: 48 random bytes are 64 URL-safe characters (RFC 7636 allows 43 to 128).
"""
REVALIDATION_BATCH: Final[int] = 50
"""External identities one revalidation pass claims at a time; the pass claims again until none is
due."""
REVALIDATION_LEASE: Final[timedelta] = timedelta(minutes=10)
"""A claimed external identity is not due again for this long, so another process skips it while
this one checks it; a process that dies mid-check leaves it due again after the lease."""
MAX_TOKENS_PER_ACCOUNT: Final[int] = 50
"""API tokens one account may hold at a time."""
TOKEN_BYTES: Final[int] = 32
"""256 bits of randomness."""
TOUCH_INTERVAL: Final[timedelta] = timedelta(hours=1)
"""Using a session only writes `last_used_at` when it is older than this: a read-only request should
not cost a database write each time, and it is tiny next to the 7-day idle timeout. Consequence:
idle expiry is accurate to this interval, not to the second.
"""

ACCESS_LINK_REFRESH: Final[timedelta] = timedelta(hours=1)
"""A Cloudflare Access visit writes its account's link (``access_until``, the role from
``admin_emails``) only when the link was written longer ago than this, or the role changed: a
request should not cost a database write each time."""
ACCESS_LINK_LIFETIME: Final[timedelta] = timedelta(days=30)
"""An account created by Cloudflare Access keeps using its sessions and API tokens this long after
its owner last came through Access; Access itself keeps a removed person away from the origin."""
