"""What an account may do: its library roles, library creation and its memberships."""

from dataclasses import dataclass

from exactdocs.identity.dtos import (
    AccountMemberships,
    LibraryCreationQuery,
    LibraryRoles,
    LibraryRolesQuery,
    MembershipsQuery,
)
from exactdocs.identity.models import LibraryCreationPolicy, Role, RuleGrant
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    LibraryGrantRepository,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._resolution import _caller_memberships, _library_roles


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolveLibraryRolesUseCase:
    """Implements ``ports.driving.ResolveLibraryRoles``."""

    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external accounts, for their groups."""
    grants: LibraryGrantRepository
    """Who holds which role on which library."""
    rules: RoleRules | None = None
    """The role rules in force."""

    async def __call__(self, query: LibraryRolesQuery) -> LibraryRoles:
        """Return the account's effective role on each library it has one on.

        Args:
            query: The account and the libraries.

        Returns:
            Library ID to role.
        """
        roles = await _library_roles(
            accounts=self.accounts,
            externals=self.externals,
            grants=self.grants,
            account_id=query.account_id,
            libraries=query.libraries,
            external_identity=query.external_identity,
            rules=self.rules,
        )
        return LibraryRoles(roles=dict(roles))


@dataclass(frozen=True, slots=True, kw_only=True)
class CanCreateLibraryUseCase:
    """Implements ``ports.driving.CanCreateLibrary`` using current trusted identity state."""

    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """Current stored provider groups for ordinary credentials."""
    policy: LibraryCreationPolicy | None = None
    """None preserves creation by every authenticated caller; empty allows operators only."""
    rules: RoleRules | None = None
    """The role rules in force: a matching ``create_libraries`` rule allows it too."""

    async def __call__(self, query: LibraryCreationQuery) -> bool:
        """Resolve permission without accepting display names or stale OAuth groups.

        Args:
            query: The stable caller and optional verified OAuth principal.

        Returns:
            Whether the valid caller is an operator or matches the creation policy.
        """
        caller = await _caller_memberships(
            self.accounts, self.externals, query.account_id, query.external_identity
        )
        if caller is None:
            return False
        operator, memberships = caller
        if operator or self.policy is None or query.account_id in self.policy.users:
            return True
        if self.policy.groups.intersection(memberships.groups):
            return True
        return self.rules is not None and any(
            rule.grant is RuleGrant.CREATE_LIBRARIES
            for rule in await self.rules.matching(memberships)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class GetMembershipsUseCase:
    """Implements ``ports.driving.GetMemberships`` using current trusted identity state."""

    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """Current stored provider groups for ordinary credentials."""

    async def __call__(self, query: MembershipsQuery) -> AccountMemberships | None:
        """Resolve the caller's role and groups as library roles do (``_caller_memberships``).

        Args:
            query: The stable caller and optional verified OAuth principal.

        Returns:
            The role and the groups; ``None`` for a disabled or unknown account.
        """
        caller = await _caller_memberships(
            self.accounts, self.externals, query.account_id, query.external_identity
        )
        if caller is None:
            return None
        operator, memberships = caller
        role = Role.ADMIN if operator else Role.USER
        return AccountMemberships(role=role, groups=sorted(memberships.groups))
