"""Sessions and activity: what every sign-in and identified caller records."""

import logging
import secrets
from datetime import datetime

from pydantic import SecretStr

from exactdocs.identity.constants import ABSOLUTE_TIMEOUT, IDLE_TIMEOUT, TOKEN_BYTES
from exactdocs.identity.dtos import AccountSummary, SessionGrant
from exactdocs.identity.models import Account, AccountId, Session, activity_hour, hash_token
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SessionRepository,
)
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


async def record_activity(accounts: AccountRepository, account: Account, now: datetime) -> None:
    """Record that the account was active at ``now``: at most one write per hour.

    Activity is a sign-in (a password, an identity provider) or a request authenticated as the
    account (a session, an API token, a provider's ID token through MCP, Cloudflare Access). It is
    kept to the hour (``activity_hour``), so the write is skipped while the recorded hour is the
    current one, and the account was read for the request anyway: no extra read either. A write
    that fails is logged, never raised: bookkeeping must not refuse a valid caller.

    Args:
        accounts: Where accounts are stored.
        account: The account, as read for this request.
        now: When it was active.
    """
    if not account.activity_due(now):
        return
    try:
        await accounts.record_activity(account.id, activity_hour(now))
    except Exception:  # ruff: ignore[catch-exception-or-base-exception] - bookkeeping must not break a valid caller
        logger.warning("could not record account activity")


async def start_session(
    sessions: SessionRepository,
    clock: Clock,
    account: AccountSummary,
    previous_token: str | None,
) -> SessionGrant:
    """Start a session for an account whose sign-in just succeeded (password or provider).

    The session the request arrived with (``previous_token``) is deleted, so signing in again
    does not leave a stale row behind, and expired sessions are pruned.

    Args:
        sessions: Where browser sessions are stored.
        clock: The current time.
        account: The account signing in.
        previous_token: The caller's current session token, if any.

    Returns:
        The new session, with its secret token.
    """
    now = clock.now()
    if previous_token:
        await sessions.delete(hash_token(previous_token))
    await sessions.delete_expired(
        idle_before=now - IDLE_TIMEOUT, created_before=now - ABSOLUTE_TIMEOUT
    )
    token = secrets.token_urlsafe(TOKEN_BYTES)  # a new one every time: no session fixation
    await sessions.add(
        Session(
            token_hash=hash_token(token),
            account_id=AccountId(account.id),
            created_at=now,
            last_used_at=now,
        )
    )
    return SessionGrant(
        token=SecretStr(token), account=account, max_age=int(ABSOLUTE_TIMEOUT.total_seconds())
    )


async def external_access_ended(
    externals: ExternalIdentityRepository, account: Account, now: datetime
) -> bool:
    """Whether an external account's access has ended (``access_until`` passed, or no link).

    A local account's access never ends this way.

    Args:
        externals: The links of external identities.
        account: The account.
        now: The current time.

    Returns:
        ``True`` for an external account without access at ``now``.
    """
    if not account.is_external:
        return False
    link = await externals.get_for_account(account.id)
    return link is None or not link.has_access(now)
