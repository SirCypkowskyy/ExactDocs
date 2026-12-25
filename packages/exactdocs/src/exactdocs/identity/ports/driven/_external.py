"""The links of external identities to accounts."""

from collections.abc import Mapping
from datetime import datetime
from typing import Literal, Protocol

from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalIdentity,
    Memberships,
    Role,
    SignInRules,
)

type LinkOutcome = Account | Literal["username_taken", "already_linked"]
"""What became of storing a new account with its link: stored, refused because the username is
taken, or refused because another sign-in linked the identity first."""


AttachOutcome = Literal["linked", "identity_taken", "provider_taken"]
"""What became of linking an identity to an existing account: stored, refused because the
identity is linked already (to whichever account), or refused because the account has an identity
of the provider already."""


class ExternalIdentityRepository(Protocol):
    """Links between external identities and accounts, with each account's groups.

    Shares the accounts' storage: creating a linked account and recording a sign-in change the
    account (its row, its role) in the same transaction as the link. An account has at most one
    identity per provider, and at most one *origin* (the identity it was created through,
    ``linked_at`` unset); the role, the groups and the access are the origin's alone.
    """

    async def get(self, issuer: str, subject: str) -> ExternalIdentity | None:
        """Return the link of this identity, or ``None``.

        Args:
            issuer: The provider's issuer.
            subject: The person's identifier at the issuer.

        Returns:
            The link, or ``None``.
        """
        ...

    async def get_for_account(self, account_id: AccountId) -> ExternalIdentity | None:
        """Return the account's origin, or ``None`` (a local account has none).

        Args:
            account_id: The account's id.

        Returns:
            The identity the account was created through, or ``None``.
        """
        ...

    async def list_for_account(self, account_id: AccountId) -> list[ExternalIdentity]:
        """Return every identity linked to the account: its origin first, then by provider.

        Args:
            account_id: The account's id.

        Returns:
            The identities.
        """
        ...

    async def link(self, identity: ExternalIdentity) -> AttachOutcome:
        """Link an identity to an existing account (``linked_at`` set), atomically.

        Args:
            identity: The identity, its ``account_id`` the account's.

        Returns:
            ``linked``; ``identity_taken`` when the identity is linked already (to any account);
            ``provider_taken`` when the account has an identity of the provider (nothing is
            stored then).
        """
        ...

    async def unlink(self, account_id: AccountId, provider: str) -> bool:
        """Remove the account's identity of a provider, never its origin.

        Args:
            account_id: The account.
            provider: The provider's name.

        Returns:
            ``True`` when one was removed; ``False`` when the account has none of the provider
            that is not its origin.
        """
        ...

    async def record_linked_sign_in(self, identity: ExternalIdentity, at: datetime) -> None:
        """Note a sign-in through an identity linked from Account settings (its time only).

        Args:
            identity: The identity.
            at: When it signed in.
        """
        ...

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
            account: The new account (without a password).
            identity: Its link.
            groups: Its groups, as ExactDocs stores them.
            roles: Its role claim values.
            role_policy: The configured policy to evaluate during the write.

        Returns:
            The created account; ``username_taken`` when another account has the username;
            ``already_linked`` when the identity was linked meanwhile (nothing is stored).

        Raises:
            AccountDisabledError: A disable won the write turn.
            LastOperatorError: The change would demote the last enabled admin.
        """
        ...

    async def record_check(
        self,
        identity: ExternalIdentity,
        *,
        role_policy: SignInRules,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
    ) -> Role:
        """Store a successful sign-in or revalidation, in one transaction.

        The link's times and tokens, the account's role, its groups and its role claim values
        (replacing the old ones).

        Args:
            identity: The link as it is now.
            role_policy: The configured policy to evaluate during the write.
            groups: The account's groups now, as ExactDocs stores them.
            roles: The account's role claim values now.

        Returns:
            The role committed with this sign-in.

        Raises:
            AccountDisabledError: A disable won the write turn.
            LastOperatorError: The change would demote the last enabled admin.
        """
        ...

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

        A revalidation waits on the provider between ``claim_due`` and this write. Meanwhile a
        disable may have dropped the tokens, a refused sign-in or a revocation may have ended
        access, and a sign-in (or another pass, after the lease) may have stored newer tokens.
        The write happens, in one transaction, only when the link still holds the tokens and
        the sign-in, check and access times it was claimed with and its account is not
        disabled; otherwise nothing is stored and the newer state stands.

        Args:
            claimed: The link as ``claim_due`` returned it.
            checked: The link after the check.
            role_policy: The configured policy to evaluate during the write.
            groups: The account's groups now, as ExactDocs stores them.
            roles: The account's role claim values now.

        Returns:
            ``True`` when stored; ``False`` when the link had changed (nothing is stored).

        Raises:
            AccountDisabledError: A disable won the write turn.
            LastOperatorError: The change would demote the last enabled admin.
        """
        ...

    async def revoke(self, account_id: AccountId, now: datetime) -> None:
        """End the account's access at ``now`` (its origin's); drop its tokens, groups and roles.

        Args:
            account_id: The account.
            now: The current time.
        """
        ...

    async def forget_tokens(self, account_id: AccountId) -> None:
        """Drop the account's sealed tokens (nothing happens for a local account).

        Args:
            account_id: The account.
        """
        ...

    async def claim_due(
        self, now: datetime, *, lease_until: datetime, limit: int
    ) -> list[ExternalIdentity]:
        """Return links due for a check that have a token to check with, and lease them.

        Each returned link is due again only at ``lease_until``, so another process (or pass)
        skips it meanwhile; two concurrent claims never return the same link.

        Args:
            now: The current time: links with ``next_check_at`` at or before it are due.
            lease_until: Until when the claimed links are not due again.
            limit: The most links to claim.

        Returns:
            The claimed links, as they were before the lease.
        """
        ...

    async def groups_by_account(self) -> Mapping[AccountId, tuple[str, list[str]]]:
        """Return the provider and the groups of every account created through a provider.

        Returns:
            For each account with an origin: the origin's provider name and its groups, sorted.
        """
        ...

    async def groups_of(self, account_id: AccountId) -> frozenset[str]:
        """Return the groups of one account (empty for a local account).

        Args:
            account_id: The account.

        Returns:
            Its groups, as ExactDocs stores them.
        """
        ...

    async def memberships_of(self, account_id: AccountId) -> Memberships:
        """Return what role rules can match about one account.

        Args:
            account_id: The account.

        Returns:
            Its origin's provider, its groups and its role claim values; no provider for a
            local account.
        """
        ...

    async def memberships_by_account(self) -> Mapping[AccountId, Memberships]:
        """Return the memberships of every account created through a provider.

        Returns:
            For each account with an origin: its provider, groups and role claim values.
        """
        ...
