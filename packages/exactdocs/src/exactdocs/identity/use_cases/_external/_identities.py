"""The account an external identity signs into: found by its link, created, or refused."""

import logging
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import uuid7

from exactdocs.identity.errors import (
    AccountDisabledError,
    ExternalSignInFailedError,
    LastOperatorError,
    NoLinkedAccountError,
    NotAllowedError,
    ProviderAccessRevokedError,
    UsernameUnavailableError,
)
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalGrant,
    ExternalIdentity,
    Role,
    SignInPolicy,
    SignInRules,
)
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SecretBox,
    SessionRepository,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._resolution import sign_in_rules
from exactdocs.identity.use_cases._sign_in._sessions import external_access_ended
from exactdocs.identity.use_cases._usernames import username_candidates
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityAccounts:
    """Finds the account of an identity the provider vouched for, creates it, or refuses.

    The identity reaches its account by (issuer, subject) only; a first sign-in creates an
    account, never taking over one by name (unless the provider creates no accounts: then an
    identity no account has linked is refused).
    """

    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    box: SecretBox
    """Seals the refresh token before it is stored."""
    clock: Clock
    """The current time."""
    rules: RoleRules | None = None
    """The role rules in force, for the role."""

    async def account_for(self, policy: SignInPolicy, grant: ExternalGrant) -> Account:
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
                return await self.account_for(policy, grant)  # the link exists now
        raise UsernameUnavailableError([c.value for c in candidates])

    async def _end_access(self, account_id: AccountId, now: datetime) -> None:
        """End an external account's access now: its sessions go, its tokens are refused.

        Args:
            account_id: The account.
            now: The current time.
        """
        await self.externals.revoke(account_id, now)
        await self.sessions.delete_for_account(account_id)
