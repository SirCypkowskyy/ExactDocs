"""The links of external identities to accounts, and every change to them."""

from dataclasses import dataclass, replace
from datetime import datetime

from exactdocs.identity.adapters.driven.memory._external._reads import ExternalIdentityReads
from exactdocs.identity.adapters.driven.memory._role_edits import apply_roles, current_accounts
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalIdentity,
    Memberships,
    Role,
    RoleSnapshot,
    SignInRules,
    sign_in_role,
)
from exactdocs.identity.ports.driven import AttachOutcome, LinkOutcome


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryExternalIdentityRepository(ExternalIdentityReads):
    """Implements ``ports.driven.ExternalIdentityRepository`` over an in-memory account store."""

    def _sign_in_role(
        self,
        identity: ExternalIdentity,
        groups: frozenset[str],
        roles: frozenset[str],
        policy: SignInRules,
    ) -> Role:
        """Resolve the role before publishing the identity changes.

        Args:
            identity: The proposed origin.
            groups: Current provider groups.
            roles: Current provider roles.
            policy: Configured policy or fixed provider role.

        Returns:
            The role authorized for this write.
        """
        found = Memberships(provider=identity.provider, groups=groups, roles=roles)
        return sign_in_role(
            RoleSnapshot(
                stored=tuple(self.role_repository.rules.values()),
                accounts=current_accounts(self.accounts),
                memberships={identity.account_id: found},
            ),
            identity.account_id,
            policy,
        )

    async def link(self, identity: ExternalIdentity) -> AttachOutcome:
        """Link an identity to an existing account, unless it or the provider is taken.

        Args:
            identity: The identity, its ``account_id`` the account's.

        Returns:
            ``linked``, ``identity_taken`` or ``provider_taken``.
        """
        if (identity.issuer, identity.subject) in self.links:
            return "identity_taken"
        if any(
            ln.account_id == identity.account_id and ln.provider == identity.provider
            for ln in self.links.values()
        ):
            return "provider_taken"
        self.links[identity.issuer, identity.subject] = identity
        return "linked"

    async def unlink(self, account_id: AccountId, provider: str) -> bool:
        """Remove the account's identity of a provider, never its origin.

        Args:
            account_id: The account.
            provider: The provider's name.

        Returns:
            ``True`` when one was removed.
        """
        found = next(
            (
                key
                for key, ln in self.links.items()
                if ln.account_id == account_id and ln.provider == provider and not ln.is_origin
            ),
            None,
        )
        if found is None:
            return False
        del self.links[found]
        return True

    async def record_linked_sign_in(self, identity: ExternalIdentity, at: datetime) -> None:
        """Note a sign-in through a linked identity (its times only).

        Args:
            identity: The identity.
            at: When it signed in.
        """
        current = self.links.get((identity.issuer, identity.subject))
        if current is not None and not current.is_origin:
            self.links[identity.issuer, identity.subject] = replace(
                current, signed_in_at=at, checked_at=at
            )

    async def create_linked_account(
        self,
        account: Account,
        identity: ExternalIdentity,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
        *,
        role_policy: SignInRules,
    ) -> LinkOutcome:
        """Store a new account, its link, its groups and its roles, all or nothing.

        Args:
            account: The new account.
            identity: Its link.
            groups: Its groups.
            roles: Its role claim values.
            role_policy: The configured policy to evaluate during the write.

        Returns:
            The created account, ``username_taken`` or ``already_linked``.
        """
        if (identity.issuer, identity.subject) in self.links:
            return "already_linked"
        account = replace(account, role=self._sign_in_role(identity, groups, roles, role_policy))
        if not await self.accounts.add(account):
            return "username_taken"
        self.links[identity.issuer, identity.subject] = identity
        self.groups[account.id] = groups
        self.roles[account.id] = roles
        return account

    async def record_check(
        self,
        identity: ExternalIdentity,
        *,
        role_policy: SignInRules,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
    ) -> Role:
        """Store a successful sign-in or revalidation.

        Args:
            identity: The link as it is now.
            role_policy: The configured policy to evaluate during the write.
            groups: The account's groups now.
            roles: The account's role claim values now.

        Returns:
            The role committed with this sign-in.
        """
        authorized = self._sign_in_role(identity, groups, roles, role_policy)
        apply_roles(self.accounts, {identity.account_id: authorized})
        self.links[identity.issuer, identity.subject] = identity
        self.groups[identity.account_id] = groups
        self.roles[identity.account_id] = roles
        return authorized

    async def record_revalidation(
        self,
        claimed: ExternalIdentity,
        checked: ExternalIdentity,
        *,
        role_policy: SignInRules,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
    ) -> bool:
        """Store a successful revalidation, unless the link changed since it was claimed.

        Args:
            claimed: The link as ``claim_due`` returned it.
            checked: The link after the check.
            role_policy: The configured policy to evaluate during the write.
            groups: The account's groups now.
            roles: The account's role claim values now.

        Returns:
            ``True`` when stored; ``False`` when the link had changed.
        """
        current = self.links.get((claimed.issuer, claimed.subject))
        account = await self.accounts.get_by_id(claimed.account_id)
        if current is None or account is None or account.is_disabled:
            return False
        if _revision(current) != _revision(claimed):
            return False
        await self.record_check(checked, role_policy=role_policy, groups=groups, roles=roles)
        return True

    async def revoke(self, account_id: AccountId, now: datetime) -> None:
        """End the account's access now, dropping its tokens and groups.

        Args:
            account_id: The account.
            now: The current time.
        """
        link = await self.get_for_account(account_id)
        if link is not None:
            self.links[link.issuer, link.subject] = replace(
                link, access_until=now, sealed_tokens=None
            )
        self.groups.pop(account_id, None)
        self.roles.pop(account_id, None)

    async def forget_tokens(self, account_id: AccountId) -> None:
        """Drop the account's sealed tokens.

        Args:
            account_id: The account.
        """
        link = await self.get_for_account(account_id)
        if link is not None:
            self.links[link.issuer, link.subject] = replace(link, sealed_tokens=None)

    async def claim_due(
        self, now: datetime, *, lease_until: datetime, limit: int
    ) -> list[ExternalIdentity]:
        """Return due links that hold a token, leasing them until ``lease_until``.

        Args:
            now: The current time.
            lease_until: Until when the claimed links are not due again.
            limit: The most links to claim.

        Returns:
            The claimed links, as they were before the lease.
        """
        due = sorted(
            (
                ln
                for ln in self.links.values()
                if ln.is_origin and ln.sealed_tokens and ln.next_check_at <= now
            ),
            key=lambda ln: ln.next_check_at,
        )[:limit]
        for link in due:
            self.links[link.issuer, link.subject] = replace(link, next_check_at=lease_until)
        return due


def _revision(link: ExternalIdentity) -> tuple[object, ...]:
    """Return what a sign-in, a revalidation, a revocation or a disable changes in a link.

    The lease (``next_check_at``) is left out: claiming a link changes it.

    Args:
        link: The link.

    Returns:
        The fields compared before a revalidation is stored.
    """
    return (
        link.account_id,
        link.sealed_tokens,
        link.signed_in_at,
        link.checked_at,
        link.access_until,
    )
