"""Who the caller is: by browser session or API token, and the session state the UI reads."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.identity.constants import TOUCH_INTERVAL
from exactdocs.identity.dtos import (
    AccountSummary,
    ApiTokenIdentity,
    SessionState,
    SignInProviderSummary,
)
from exactdocs.identity.errors import InvalidTokenError, NotSignedInError
from exactdocs.identity.models import SignInPolicy, hash_token
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SessionRepository,
    TokenRepository,
)
from exactdocs.identity.ports.driving import IdentifyAccessCaller, IdentifyCaller
from exactdocs.identity.use_cases._sign_in._sessions import external_access_ended, record_activity
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentifyCallerUseCase:
    """Implements ``ports.driving.IdentifyCaller``.

    For an external account (no password) it reads the account's link too: one more query per
    request, on purpose. It is what makes access end at ``access_until`` even when no
    revalidation runs (fail closed); do not cache it or skip it to save the query.
    """

    sessions: SessionRepository
    """Where browser sessions are stored."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external accounts, whose access ends at their ``access_until``."""
    clock: Clock
    """The current time."""

    async def __call__(self, token: str | None) -> AccountSummary:
        """Return the owner of a live session, or raise ``NotSignedInError``.

        Args:
            token: The session token, or ``None`` when the request carried none.

        Returns:
            The signed-in account.

        Raises:
            NotSignedInError: No token, or its session is unknown, expired or of a deleted or
                disabled account, or of an external account whose access has ended.
        """
        if not token:
            raise NotSignedInError
        token_hash = hash_token(token)
        # The lookup compares hashes of random tokens, so there is no secret to learn from its
        # timing: an attacker cannot steer which hash a guess produces.
        session = await self.sessions.get(token_hash)
        if session is None:
            raise NotSignedInError
        now = self.clock.now()
        account = (
            None if session.is_expired(now) else await self.accounts.get_by_id(session.account_id)
        )
        if (
            account is None
            or account.is_disabled
            or await external_access_ended(self.externals, account, now)
        ):
            # Expired, or its account is gone or disabled. Disabling deletes the account's
            # sessions already; this also refuses one a sign-in racing the disable created.
            # An external account whose access ended (lost membership, no check within the
            # grace) fails closed here even when no revalidation ran.
            await self.sessions.delete(token_hash)
            raise NotSignedInError
        if now - session.last_used_at >= TOUCH_INTERVAL:
            await self.sessions.touch(token_hash, now)
        await record_activity(self.accounts, account, now)
        return AccountSummary.from_model(account)


@dataclass(frozen=True, slots=True, kw_only=True)
class GetSessionStateUseCase:
    """Implements ``ports.driving.GetSessionState``.

    A live session cookie wins; without one, a Cloudflare Access token signs its owner in (when
    Access is configured), and the state says so, with where to sign out of Access.
    """

    accounts: AccountRepository
    """Where accounts are stored."""
    identify_caller: IdentifyCaller
    """Resolves the session token."""
    policies: Mapping[str, SignInPolicy] = field(default_factory=dict)
    """The configured identity providers, offered on the sign-in page."""
    identify_access: IdentifyAccessCaller | None = None
    """Resolves a Cloudflare Access token; ``None`` while Access is not configured."""
    access_sign_out_url: str | None = None
    """Where the browser signs out of Cloudflare Access."""

    async def __call__(
        self, token: str | None, access_assertion: str | None = None
    ) -> SessionState:
        """Report the setup, signed-out or signed-in state for the token.

        Args:
            token: The session token, or ``None`` when the request carried none.
            access_assertion: The Cloudflare Access token, used when no session signs anyone in.

        Returns:
            The setup and sign-in state, with the identity providers one may sign in with.
        """
        if not await self.accounts.any_exists():
            return SessionState(state="setup_required")  # the first admin is always local
        providers = [SignInProviderSummary.from_model(p) for p in self.policies.values()]
        try:
            account = await self.identify_caller(token)
        except NotSignedInError:
            pass
        else:
            return SessionState(
                state="signed_in", account=account, providers=providers, source="session"
            )
        if self.identify_access is not None and access_assertion:
            try:
                account = await self.identify_access(access_assertion)
            except NotSignedInError:
                pass
            else:
                return SessionState(
                    state="signed_in",
                    account=account,
                    providers=providers,
                    source="cloudflare_access",
                    sign_out_url=self.access_sign_out_url,
                )
        return SessionState(state="signed_out", providers=providers)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentifyTokenUseCase:
    """Implements ``ports.driving.IdentifyToken``.

    For an external account (no password) it reads the account's link too: one more query per
    request, on purpose. It is what makes access end at ``access_until`` even when no
    revalidation runs (fail closed); do not cache it or skip it to save the query.
    """

    tokens: TokenRepository
    """Where API tokens are stored."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external accounts, whose tokens are refused once their access ended."""
    clock: Clock
    """The current time."""

    async def __call__(self, token: str) -> ApiTokenIdentity:
        """Return the account the token acts as, or raise ``InvalidTokenError``.

        Args:
            token: The API token's secret.

        Returns:
            The account the token acts as.

        Raises:
            InvalidTokenError: The token is unknown, expired, or its account is gone or disabled,
                or is an external account whose access has ended (until it signs in again).
        """
        token_hash = hash_token(token)
        # Looked up by the hash of a random secret, like sessions: no timing to learn from.
        found = await self.tokens.get(token_hash)
        if found is None:
            raise InvalidTokenError
        now = self.clock.now()
        if found.is_expired(now):
            raise InvalidTokenError
        account = await self.accounts.get_by_id(found.account_id)
        if (
            account is None
            or account.is_disabled
            or await external_access_ended(self.externals, account, now)
        ):
            raise InvalidTokenError
        if found.last_used_at is None or now - found.last_used_at >= TOUCH_INTERVAL:
            try:
                await self.tokens.touch(token_hash, now)
            except Exception:  # ruff: ignore[catch-exception-or-base-exception] - bookkeeping must not break a valid token
                logger.warning("could not record API token use")
        await record_activity(self.accounts, account, now)
        return ApiTokenIdentity(
            **AccountSummary.from_model(account).model_dump(),
            token_id=found.id,
            library_ids=found.library_ids,
        )
