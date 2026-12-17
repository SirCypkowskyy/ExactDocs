"""The role-rule ports, built together so ``IdentityModule.build`` names one module for them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.identity.models import LibraryCreationPolicy
from exactdocs.identity.ports.driven import (
    AccessLog,
    AccountRepository,
    ExternalIdentityRepository,
    LibraryGrantRepository,
)
from exactdocs.identity.ports.driving import (
    AddRoleRule,
    CanCreateLibrary,
    GetMemberships,
    ListRoleRules,
    RemoveRoleRule,
    ResolveLibraryRoles,
)
from exactdocs.identity.use_cases._role_rules._admin import (
    AddRoleRuleUseCase,
    ListRoleRulesUseCase,
    RemoveRoleRuleUseCase,
    RuleAdmin,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._permissions import (
    CanCreateLibraryUseCase,
    GetMembershipsUseCase,
    ResolveLibraryRolesUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleRuleOperations:
    """What the role rules give an account, and the rules an operator edits."""

    can_create_library: CanCreateLibrary
    """Resolve the instance-wide creation permission."""
    get_memberships: GetMemberships
    """An account's role and groups, for rules another domain keeps about them (#731)."""
    resolve_library_roles: ResolveLibraryRoles
    """Tell what an account may do with libraries (the highest role it or its groups hold)."""
    list_role_rules: ListRoleRules
    """List every role rule and the providers rules can name (operators)."""
    add_role_rule: AddRoleRule
    """Add a role rule (operators)."""
    remove_role_rule: RemoveRoleRule
    """Remove a stored role rule (operators)."""

    @classmethod
    def build(
        cls,
        *,
        repository: AccountRepository,
        externals: ExternalIdentityRepository,
        library_grants: LibraryGrantRepository,
        access_log: AccessLog,
        clock: Clock,
        rules: RoleRules,
        library_creation: LibraryCreationPolicy | None,
    ) -> Self:
        """Build the role-rule ports around the given driven adapters.

        Args:
            repository: Where accounts are stored.
            externals: The links of external identities to accounts.
            library_grants: Who holds which role on which library.
            access_log: The log of grants, revocations, ownership transfers and deletions.
            clock: The current time.
            rules: The role rules in force.
            library_creation: Optional instance-wide creation allowlist.

        Returns:
            The ports, wired.
        """
        rule_admin = RuleAdmin(accounts=repository, rules=rules, log=access_log, clock=clock)
        return cls(
            can_create_library=CanCreateLibraryUseCase(
                accounts=repository, externals=externals, policy=library_creation, rules=rules
            ),
            get_memberships=GetMembershipsUseCase(accounts=repository, externals=externals),
            resolve_library_roles=ResolveLibraryRolesUseCase(
                accounts=repository, externals=externals, grants=library_grants, rules=rules
            ),
            list_role_rules=ListRoleRulesUseCase(admin=rule_admin),
            add_role_rule=AddRoleRuleUseCase(admin=rule_admin),
            remove_role_rule=RemoveRoleRuleUseCase(admin=rule_admin),
        )
