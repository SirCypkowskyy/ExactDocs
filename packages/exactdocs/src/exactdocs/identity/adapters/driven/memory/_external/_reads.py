"""What ``InMemoryExternalIdentityRepository`` keeps and reads without changing it."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.identity.adapters.driven.memory._accounts._users import InMemoryAccountRepository
from exactdocs.identity.adapters.driven.memory._role_rules import InMemoryRoleRuleRepository
from exactdocs.identity.models import AccountId, ExternalIdentity, Memberships


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalIdentityReads:
    """The links, groups and roles the repository keeps, and what it reads of them."""

    accounts: InMemoryAccountRepository
    """The accounts the links point to (they share its storage, as the tables do)."""
    links: dict[tuple[str, str], ExternalIdentity] = field(default_factory=dict)
    """The links, by (issuer, subject)."""
    groups: dict[AccountId, frozenset[str]] = field(default_factory=dict)
    """Each linked account's groups."""
    roles: dict[AccountId, frozenset[str]] = field(default_factory=dict)
    """Each linked account's role claim values."""

    role_repository: InMemoryRoleRuleRepository = field(init=False, repr=False, compare=False)
    """The rule store shared by edits and sign-in."""

    def __post_init__(self) -> None:
        """Bind the rule editor to these accounts and origin memberships."""
        repository = InMemoryRoleRuleRepository(
            accounts=self.accounts, memberships=self._memberships, rules={}
        )
        object.__setattr__(self, "role_repository", repository)

    async def get(self, issuer: str, subject: str) -> ExternalIdentity | None:
        """Return the link of this identity, or ``None``.

        Args:
            issuer: The provider's issuer.
            subject: The person's identifier at the issuer.

        Returns:
            The link, or ``None``.
        """
        return self.links.get((issuer, subject))

    async def get_for_account(self, account_id: AccountId) -> ExternalIdentity | None:
        """Return the account's origin, or ``None``.

        Args:
            account_id: The account's id.

        Returns:
            The identity the account was created through, or ``None``.
        """
        return next(
            (ln for ln in self.links.values() if ln.account_id == account_id and ln.is_origin),
            None,
        )

    async def list_for_account(self, account_id: AccountId) -> list[ExternalIdentity]:
        """Return every identity linked to the account: its origin first, then by provider.

        Args:
            account_id: The account's id.

        Returns:
            The identities.
        """
        return sorted(
            (ln for ln in self.links.values() if ln.account_id == account_id),
            key=lambda ln: (not ln.is_origin, ln.provider),
        )

    async def groups_by_account(self) -> Mapping[AccountId, tuple[str, list[str]]]:
        """Return the provider and the groups of every account created through a provider.

        Returns:
            For each account with an origin: the origin's provider name and its groups, sorted.
        """
        return {
            ln.account_id: (ln.provider, sorted(self.groups.get(ln.account_id, ())))
            for ln in self.links.values()
            if ln.is_origin
        }

    async def groups_of(self, account_id: AccountId) -> frozenset[str]:
        """Return the groups of one account (empty for a local account).

        Args:
            account_id: The account.

        Returns:
            Its groups.
        """
        return self.groups.get(account_id, frozenset())

    async def memberships_by_account(self) -> Mapping[AccountId, Memberships]:
        """Return the memberships of every account created through a provider.

        Returns:
            For each account with an origin: its provider, groups and role claim values.
        """
        return self._memberships()

    def _memberships(self) -> dict[AccountId, Memberships]:
        """Read the origin links and claims without giving up the event loop.

        Returns:
            The current memberships by account.
        """
        return {
            ln.account_id: Memberships(
                provider=ln.provider,
                groups=self.groups.get(ln.account_id, frozenset()),
                roles=self.roles.get(ln.account_id, frozenset()),
            )
            for ln in self.links.values()
            if ln.is_origin
        }

    async def memberships_of(self, account_id: AccountId) -> Memberships:
        """Return the account's origin provider, groups and role claim values.

        Args:
            account_id: The account.

        Returns:
            Its memberships; no provider for a local account.
        """
        origin = await self.get_for_account(account_id)
        return Memberships(
            provider=None if origin is None else origin.provider,
            groups=self.groups.get(account_id, frozenset()),
            roles=self.roles.get(account_id, frozenset()),
        )
