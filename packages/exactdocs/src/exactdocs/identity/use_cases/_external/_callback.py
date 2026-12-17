"""The provider's callback: finishing an external sign-in or an account link."""

import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import uuid7

from exactdocs.identity.dtos import (
    AccountSummary,
    ExternalSignInResult,
    FinishExternalSignInCommand,
)
from exactdocs.identity.errors import (
    AccountDisabledError,
    ExternalSignInFailedError,
    IdentityLinkedElsewhereError,
    LastOperatorError,
    LinkRefusedError,
    NoLinkedAccountError,
    NotAllowedError,
    ProviderAccessRevokedError,
    ProviderAlreadyLinkedError,
    UsernameUnavailableError,
)
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalGrant,
    ExternalIdentity,
    Role,
    SignInAttempt,
    SignInPolicy,
    SignInRules,
    hash_token,
)
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SecretBox,
    SessionRepository,
    SignInAttemptRepository,
    SignInProvider,
)
from exactdocs.identity.ports.driving import IdentifyCaller
from exactdocs.identity.use_cases._external._providers import configured, exchange
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._resolution import sign_in_rules
from exactdocs.identity.use_cases._sign_in._sessions import (
    external_access_ended,
    record_activity,
    start_session,
)
from exactdocs.identity.use_cases._usernames import username_candidates
from exactdocs_kernel import Clock, DomainError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishExternalSignInUseCase:
    """Implements ``ports.driving.FinishExternalSignIn``.

    The callback must come from the browser that started the attempt (its binding cookie), with
    the attempt's ``state``, within ``SIGN_IN_ATTEMPT_LIFETIME``, through the same provider; the
    attempt is taken (deleted) before anything else, so a callback works once at most. Then the
    provider's adapter exchanges the code with the attempt's PKCE verifier and validates the ID
    token (with the attempt's ``nonce``). The identity reaches its account by (issuer, subject)
    only; a first sign-in creates an account, never taking over one by name (unless the provider
    creates no accounts: then an identity no account has linked is refused).

    An attempt started by ``StartAccountLink`` must also come back from the session that started
    it (the caller's session token hashes to the attempt's ``link_session_hash``); the identity is
    then linked to that session's account, and nobody is signed in.
    """

    providers: Mapping[str, SignInProvider]
    """The configured identity providers, by name."""
    policies: Mapping[str, SignInPolicy]
    """Their policies, by name."""
    attempts: SignInAttemptRepository
    """Where started sign-ins wait for their callback."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    identify_caller: IdentifyCaller
    """Resolves the session a link comes back with to its account."""
    box: SecretBox
    """Seals the refresh token before it is stored."""
    clock: Clock
    """The current time."""
    rules: RoleRules | None = None
    """The role rules in force, for the role."""

    async def __call__(
        self, command: FinishExternalSignInCommand, previous_token: str | None = None
    ) -> ExternalSignInResult:
        """Check the callback, find or create the account and start a session (or link).

        Args:
            command: The callback and the browser's binding.
            previous_token: The caller's current session token, if any.

        Returns:
            The new session (none after a link), and where to send the browser.

        Raises:
            LinkRefusedError: A link was refused, after its attempt was found.
        """
        provider, policy = configured(self.providers, self.policies, command.provider)
        attempt = await self._take_attempt(command)
        if attempt.link_session_hash is not None:
            try:
                await self._link(provider, policy, attempt, command, previous_token)
            except DomainError as refusal:
                raise LinkRefusedError(refusal, attempt.return_to) from refusal
            return ExternalSignInResult(
                session=None, return_to=attempt.return_to, linked=policy.name
            )
        grant = await exchange(provider, policy, attempt, command)
        account = await self._account_for(policy, grant)
        await record_activity(self.accounts, account, self.clock.now())
        session = await start_session(
            self.sessions, self.clock, AccountSummary.from_model(account), previous_token
        )
        return ExternalSignInResult(session=session, return_to=attempt.return_to)

    async def _link(
        self,
        provider: SignInProvider,
        policy: SignInPolicy,
        attempt: SignInAttempt,
        command: FinishExternalSignInCommand,
        session_token: str | None,
    ) -> None:
        """Link the identity the provider vouches for to the account of the attempt's session.

        Linking an identity that is this account's already changes nothing.

        Args:
            provider: The provider's adapter.
            policy: Its policy.
            attempt: The link's attempt, taken.
            command: The callback.
            session_token: The caller's session token.

        Raises:
            ExternalSignInFailedError: The callback comes from another session (or none).
            NotAllowedError: The provider puts the person in no allowed group.
            IdentityLinkedElsewhereError: The identity is linked to another account.
            ProviderAlreadyLinkedError: The account has another identity of the provider.
        """
        expected = (attempt.link_session_hash or "").encode()
        if not session_token or not hmac.compare_digest(
            hash_token(session_token).encode(), expected
        ):
            logger.info("link through %s refused: the callback is another session's", policy.name)
            raise ExternalSignInFailedError
        account = await self.identify_caller(session_token)
        grant = await exchange(provider, policy, attempt, command)
        claims = grant.claims
        if not policy.admits(claims.groups):
            logger.info("link through %s refused: not in an allowed group", policy.name)
            raise NotAllowedError
        now = self.clock.now()
        identity = ExternalIdentity(
            issuer=claims.issuer,
            subject=claims.subject,
            account_id=AccountId(account.id),
            provider=policy.name,
            signed_in_at=now,
            checked_at=now,
            next_check_at=now,
            access_until=now,
            linked_at=now,
        )
        outcome = await self.externals.link(identity)
        if outcome == "provider_taken":
            raise ProviderAlreadyLinkedError
        if outcome == "identity_taken":
            existing = await self.externals.get(claims.issuer, claims.subject)
            if existing is None or existing.account_id != account.id:
                raise IdentityLinkedElsewhereError
            logger.info("link through %s: the identity is this account's already", policy.name)
            return
        logger.info("an identity of %s was linked to an account", policy.name)

    async def _take_attempt(self, command: FinishExternalSignInCommand) -> SignInAttempt:
        """Take the browser's attempt and check that this callback belongs to it.

        Args:
            command: The callback and the browser's binding.

        Returns:
            The attempt, now deleted.

        Raises:
            ExternalSignInFailedError: No binding, no attempt for it (never started, or used
                already), another provider, a ``state`` that does not match, or too late.
        """
        if command.binding is None:
            logger.info("external sign-in refused: the browser sent no binding cookie")
            raise ExternalSignInFailedError
        attempt = await self.attempts.take(hash_token(command.binding.get_secret_value()))
        if attempt is None:
            logger.info("external sign-in refused: no attempt for this browser (or used already)")
            raise ExternalSignInFailedError
        state = (command.state or "").encode()
        if (
            attempt.provider != command.provider
            or not hmac.compare_digest(attempt.state.encode(), state)
            or attempt.is_expired(self.clock.now())
        ):
            logger.info("external sign-in refused: provider, state or age does not match")
            raise ExternalSignInFailedError
        return attempt

    async def _account_for(self, policy: SignInPolicy, grant: ExternalGrant) -> Account:
        """Return the account of the identity, after recording this sign-in.

        Args:
            policy: The provider's policy.
            grant: The validated claims and the refresh token.

        Returns:
            The account, with its role as of now.

        Raises:
            LastOperatorError: The only enabled admin lost its provider entitlement.
            ExternalSignInFailedError: The link names an account that does not exist.
            AccountDisabledError: The linked account is disabled.
            NotAllowedError: The provider puts the person in no allowed group (their access, if
                they had any, ends now).
            NoLinkedAccountError: No account is linked, and the provider creates none.
        """
        claims = grant.claims
        now = self.clock.now()
        link = await self.externals.get(claims.issuer, claims.subject)
        account = None if link is None else await self.accounts.get_by_id(link.account_id)
        if link is not None and account is None:  # deleting an account deletes its link
            raise ExternalSignInFailedError
        if account is not None and account.is_disabled:
            raise AccountDisabledError
        if link is not None and account is not None and not link.is_origin:
            return await self._linked_sign_in(policy, link, account, grant, now)
        if link is None and not policy.auto_create_users:
            logger.info("external sign-in through %s refused: no account is linked", policy.name)
            raise NoLinkedAccountError
        if not policy.admits(claims.groups):
            if account is not None:
                await self._end_access(account.id, now)
            logger.info("external sign-in through %s refused: not in an allowed group", policy.name)
            raise NotAllowedError
        role_policy = sign_in_rules(self.rules, policy, claims)
        groups = policy.stored_groups(claims.groups)
        sealed = None if grant.refresh_token is None else self.box.seal(grant.refresh_token)
        identity = ExternalIdentity(
            issuer=claims.issuer,
            subject=claims.subject,
            account_id=AccountId(""),
            provider=policy.name,
            sealed_tokens=sealed,
            signed_in_at=now,
            checked_at=now,
            next_check_at=now + policy.revalidate_every,
            access_until=policy.access_until(now, refreshable=sealed is not None),
        )
        if account is not None:
            try:
                committed = await self.externals.record_check(
                    replace(identity, account_id=account.id),
                    role_policy=role_policy,
                    groups=groups,
                    roles=claims.roles,
                )
            except LastOperatorError:
                await self._end_access(account.id, now)
                raise
            return replace(account, role=committed)
        return await self._create_account(
            policy, grant, identity, role_policy=role_policy, groups=groups
        )

    async def _linked_sign_in(
        self,
        policy: SignInPolicy,
        link: ExternalIdentity,
        account: Account,
        grant: ExternalGrant,
        now: datetime,
    ) -> Account:
        """Sign in through an identity linked from Account settings: it only opens the door.

        The account keeps its role and groups; an account created through another provider must
        still have access through that one (its origin).

        Args:
            policy: The provider's policy.
            link: The linked identity.
            account: Its account (enabled).
            grant: The validated claims (the refresh token is not kept).
            now: The current time.

        Returns:
            The account, as it is.

        Raises:
            NotAllowedError: The provider puts the person in no allowed group.
            ProviderAccessRevokedError: The account follows another provider, whose access ended.
        """
        if not policy.admits(grant.claims.groups):
            logger.info("external sign-in through %s refused: not in an allowed group", policy.name)
            raise NotAllowedError
        if await external_access_ended(self.externals, account, now):
            logger.info(
                "sign-in through linked %s refused: the account's access ended", policy.name
            )
            raise ProviderAccessRevokedError
        await self.externals.record_linked_sign_in(link, now)
        return account

    async def _create_account(
        self,
        policy: SignInPolicy,
        grant: ExternalGrant,
        identity: ExternalIdentity,
        *,
        role_policy: SignInRules,
        groups: frozenset[str],
    ) -> Account:
        """Create the account of a first sign-in (just in time), linked to the identity.

        The username comes from the provider (or the email's local part); when another account
        has it, ``<username>@<provider>``. An existing account is never linked by its name.

        Args:
            policy: The provider's policy.
            grant: The validated claims and the refresh token.
            identity: The link to store (its account id is filled in here).
            role_policy: The configured policy to evaluate during insertion.
            groups: The new account's groups.

        Returns:
            The new account; or, when a concurrent first sign-in linked the identity first,
            that one's account.

        Raises:
            UsernameUnavailableError: No usable username, or every candidate is taken.
        """
        candidates = username_candidates(grant.claims, policy.name)
        if not candidates:
            raise UsernameUnavailableError
        for username in candidates:
            account = Account(
                id=AccountId(uuid7().hex),
                username=username,
                password_hash=None,
                role=Role.USER,
                created_at=identity.signed_in_at,
            )
            linked = replace(identity, account_id=account.id)
            outcome = await self.externals.create_linked_account(
                account, linked, groups, grant.claims.roles, role_policy=role_policy
            )
            if isinstance(outcome, Account):
                return outcome
            if outcome == "already_linked":
                return await self._account_for(policy, grant)  # the link exists now
        raise UsernameUnavailableError([c.value for c in candidates])

    async def _end_access(self, account_id: AccountId, now: datetime) -> None:
        """End an external account's access now: its sessions go, its tokens are refused.

        Args:
            account_id: The account.
            now: The current time.
        """
        await self.externals.revoke(account_id, now)
        await self.sessions.delete_for_account(account_id)
