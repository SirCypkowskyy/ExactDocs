"""Sign-in through Cloudflare Access."""

import logging
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import uuid7

from exactdocs.identity.constants import (
    ACCESS_LINK_LIFETIME,
    ACCESS_LINK_REFRESH,
    ACCESS_PROVIDER,
    RESERVED_IN_USERNAME,
)
from exactdocs.identity.dtos import AccountSummary
from exactdocs.identity.errors import (
    AccessAssertionRefusedError,
    AccountDisabledError,
    InvalidUsernameError,
    LastOperatorError,
    NotSignedInError,
    ProviderUnavailableError,
)
from exactdocs.identity.models import (
    AccessClaims,
    AccessPolicy,
    Account,
    AccountId,
    ExternalIdentity,
    Role,
    SignInRules,
    Username,
)
from exactdocs.identity.ports.driven import (
    AccessAssertionVerifier,
    AccountRepository,
    ExternalIdentityRepository,
)
from exactdocs.identity.use_cases._sign_in._sessions import external_access_ended, record_activity
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentifyAccessCallerUseCase:
    """Implements ``ports.driving.IdentifyAccessCaller``.

    The verifier checks the token (signature by the team's keys, issuer, audience, times). A
    person reaches the account linked to (team domain, Access ``sub``); a first visit creates it
    when ``auto_create_users`` is on, never taking over an existing account by name. The role
    follows ``admin_emails`` at every visit. A service token acts as the existing account its
    client ID is mapped to. Every refusal is logged without the token and answers
    ``NotSignedInError``, so the request falls back to the other credentials (or none).

    A visit writes the account's link only when it is older than ``ACCESS_LINK_REFRESH`` or the
    role changed: its ``access_until`` (``ACCESS_LINK_LIFETIME`` ahead) keeps the account's
    sessions and API tokens working that long after its owner last came through Access.
    """

    verifier: AccessAssertionVerifier | None
    """Checks the token; ``None`` while Cloudflare Access is not configured (all refused)."""
    policy: AccessPolicy | None
    """Who Access signs in, and as which account."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    clock: Clock
    """The current time."""

    async def __call__(self, assertion: str | None) -> AccountSummary:
        """Return the account the Access token signs in, or raise ``NotSignedInError``.

        Args:
            assertion: The Access application token, or ``None`` when the request carried none.

        Returns:
            The account, with its role as of now.

        Raises:
            NotSignedInError: Access is not configured, the token is missing or refused, or it
                names nobody with a usable account.
        """
        if not assertion or self.verifier is None or self.policy is None:
            raise NotSignedInError
        try:
            claims = await self.verifier.verify(assertion)
        except AccessAssertionRefusedError, ProviderUnavailableError:
            raise NotSignedInError from None
        if claims.common_name:
            account = await self._service_account(self.policy, claims.common_name)
        else:
            account = await self._person(self.policy, claims)
        if account is None:
            raise NotSignedInError
        await record_activity(self.accounts, account, self.clock.now())
        return AccountSummary.from_model(account)

    async def _service_account(self, policy: AccessPolicy, client_id: str) -> Account | None:
        """Return the account a service token is mapped to, if it may be used.

        Args:
            policy: The Access policy.
            client_id: The service token's client ID (``common_name``).

        Returns:
            The account; ``None`` when the token is not mapped, or its account is missing,
            disabled or an external account whose access ended.
        """
        username = policy.service_tokens.get(client_id)
        if username is None:
            logger.info(
                "Cloudflare Access: service token %r is not mapped to an account", client_id
            )
            return None
        account = await self.accounts.get(username)
        if account is None:
            logger.warning(
                "Cloudflare Access: service token %r is mapped to %r, which does not exist",
                client_id,
                username.value,
            )
            return None
        if account.is_disabled or await external_access_ended(
            self.externals, account, self.clock.now()
        ):
            logger.info("Cloudflare Access: the account of service token %r is disabled", client_id)
            return None
        return account

    async def _person(self, policy: AccessPolicy, claims: AccessClaims) -> Account | None:
        """Return the account of the person the token names, creating it on a first visit.

        Args:
            policy: The Access policy.
            claims: The checked claims.

        Returns:
            The account, with its role as of now; ``None`` when the token names no person, the
            account is disabled or gone, or a first visit may not (or cannot) create one.
        """
        if not claims.subject or not claims.email:
            logger.info("Cloudflare Access: a token names neither a person nor a service token")
            return None
        now = self.clock.now()
        role = policy.role_for(claims.email)
        link = await self.externals.get(policy.team_domain, claims.subject)
        if link is None:
            if not policy.auto_create_users:
                logger.info(
                    "Cloudflare Access: no account is linked to this person and "
                    "auto_create_users is off"
                )
                return None
            return await self._create_account(policy, claims, role, now)
        account = await self.accounts.get_by_id(link.account_id)
        if account is None or account.is_disabled:
            logger.info("Cloudflare Access: the linked account is disabled or gone")
            return None
        if account.role != role or now - link.checked_at >= ACCESS_LINK_REFRESH:
            until = now + ACCESS_LINK_LIFETIME
            try:
                await self.externals.record_check(
                    replace(
                        link,
                        signed_in_at=now,
                        checked_at=now,
                        next_check_at=until,
                        access_until=until,
                    ),
                    role_policy=SignInRules(fixed=role),
                    groups=frozenset(),
                )
            except AccountDisabledError, LastOperatorError:
                await self.externals.revoke(account.id, now)
                return None
        return replace(account, role=role)

    async def _create_account(
        self, policy: AccessPolicy, claims: AccessClaims, role: Role, now: datetime
    ) -> Account | None:
        """Create the account of a person's first visit, linked to their Access identity.

        Args:
            policy: The Access policy.
            claims: The checked claims (a person's).
            role: The new account's role.
            now: The current time.

        Returns:
            The new account (or the one a concurrent first visit linked); ``None`` when every
            username it could take is taken.
        """
        email = claims.email or ""
        until = now + ACCESS_LINK_LIFETIME
        identity = ExternalIdentity(
            issuer=policy.team_domain,
            subject=claims.subject,
            account_id=AccountId(""),
            provider=policy.provider,
            signed_in_at=now,
            checked_at=now,
            next_check_at=until,
            access_until=until,
        )
        for username in self._username_candidates(email):
            account = Account(
                id=AccountId(uuid7().hex),
                username=username,
                password_hash=None,
                role=role,
                created_at=now,
            )
            outcome = await self.externals.create_linked_account(
                account,
                replace(identity, account_id=account.id),
                frozenset(),
                role_policy=SignInRules(fixed=role),
            )
            if isinstance(outcome, Account):
                logger.info("Cloudflare Access: created account %r", username.value)
                return outcome
            if outcome == "already_linked":
                return await self._person(policy, claims)
        logger.warning("Cloudflare Access: no free username for a person's first visit")
        return None

    @staticmethod
    def _username_candidates(email: str) -> list[Username]:
        """Return the usernames a person's first Cloudflare Access visit may take, in order.

        The whole email, then its local part, then ``<local part>@cloudflare-access``; a name that
        is not a valid username or holds ``RESERVED_IN_USERNAME`` is skipped.

        Args:
            email: The person's email.

        Returns:
            The candidates, best first.
        """
        local = email.partition("@")[0]
        candidates: list[Username] = []
        for name in (email, local, f"{local}@{ACCESS_PROVIDER}"):
            try:
                username = Username(name)
            except InvalidUsernameError:
                continue
            if RESERVED_IN_USERNAME not in username.value and username not in candidates:
                candidates.append(username)
        return candidates
