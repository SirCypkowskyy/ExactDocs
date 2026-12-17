"""The role rules in force: the configuration file's, then the stored ones."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.identity.constants import DEFAULT_LIBRARY_ROLE_RULE
from exactdocs.identity.models import (
    LibraryCreationPolicy,
    LibraryRole,
    Memberships,
    Role,
    RoleRule,
    RuleGrant,
    RuleSource,
    SignInPolicy,
    instance_role_by_rules,
    rule_matches,
)
from exactdocs.identity.ports.driven import PrivateLibraries, RoleRuleRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleRules:
    """The role rules in force (#577): the configuration file's, then the stored ones."""

    policies: Mapping[str, SignInPolicy]
    """The configured providers, by name: their configured rules and how they match."""
    stored: RoleRuleRepository | None = None
    """The rules admins added; ``None`` for none."""
    library_creation: LibraryCreationPolicy | None = None
    """``[library_creation]``, whose groups show as ``create_libraries`` rules."""
    private: PrivateLibraries | None = None
    """Which libraries are private; ``None`` treats every library as private, so a rule for
    every library reaches none (fails closed)."""
    default_library_role: LibraryRole | None = None
    """``[auth].default_library_role``; ``None`` when unset. Only ``viewer`` makes a usable rule."""
    default_role: RoleRule | None = field(init=False, default=None)
    """``[auth].default_library_role`` as a read-only rule matching every account, for every
    library that is not private; ``None`` when unset."""

    def __post_init__(self) -> None:
        """Build ``default_role`` here, so a default role other than ``viewer`` stops the start.

        Building the rule refuses any other role (``InvalidRoleRuleError``).
        """
        if self.default_library_role is None:
            return
        rule = RoleRule(
            id=DEFAULT_LIBRARY_ROLE_RULE,
            provider=None,
            source=RuleSource.EVERYONE,
            value="",
            grant=RuleGrant(self.default_library_role.value),
            configured=True,
        )
        object.__setattr__(self, "default_role", rule)  # frozen: set once, here

    def configured(self) -> list[RoleRule]:
        """Return the providers', creation and default role rules.

        Returns:
            The configured rules.
        """
        configured = [rule for p in self.policies.values() for rule in p.configured_role_rules]
        creation = () if self.library_creation is None else self.library_creation.role_rules
        default = () if self.default_role is None else (self.default_role,)
        return [*configured, *creation, *default]

    async def in_force(self) -> list[RoleRule]:
        """Return the configured rules followed by the stored ones.

        Returns:
            The rules.
        """
        stored = [] if self.stored is None else await self.stored.stored()
        return [*self.configured(), *stored]

    async def matching(self, memberships: Memberships) -> list[RoleRule]:
        """Return the rules that apply to an account with these memberships.

        Args:
            memberships: The account's provider, groups and roles.

        Returns:
            The rules.
        """
        if memberships.provider is None and not memberships.groups:
            # A local account matches only the default role: no need to read the stored rules.
            return [] if self.default_role is None else [self.default_role]
        return [r for r in await self.in_force() if rule_matches(r, memberships, self.policies)]

    async def instance_role(self, memberships: Memberships) -> Role:
        """Return the account role the rules give (``admin_groups`` among them).

        Args:
            memberships: The account's provider, groups and roles.

        Returns:
            ``admin`` or ``user``.
        """
        return instance_role_by_rules(await self.in_force(), memberships, self.policies)

    async def reaching(self, library: str) -> list[RoleRule]:
        """Return the rules that give a role on one library, whoever they match.

        Args:
            library: The library ID, lower-case.

        Returns:
            The library-role rules that name it, or that are for every library while it is
            not private.
        """
        found = [r for r in await self.in_force() if r.grant.library_role is not None]
        private = self.private is None or bool(await self.private.private_among({library}))
        return [
            rule
            for rule in found
            if (library in rule.libraries if rule.libraries is not None else not private)
        ]

    async def library_roles(
        self, memberships: Memberships, libraries: set[str]
    ) -> dict[str, LibraryRole]:
        """Return the highest library role the rules give on each of these libraries.

        Args:
            memberships: The account's provider, groups and roles.
            libraries: Library IDs, lower-case.

        Returns:
            The role on each library a rule gives one on.
        """
        matched = [r for r in await self.matching(memberships) if r.grant.library_role]
        hidden: frozenset[str] | set[str] = frozenset()
        if any(rule.libraries is None for rule in matched):
            hidden = (
                libraries if self.private is None else await self.private.private_among(libraries)
            )
        roles: dict[str, LibraryRole] = {}
        for rule in matched:
            role = rule.grant.library_role
            reached = libraries - hidden if rule.libraries is None else libraries & rule.libraries
            for library in reached:
                if role is not None and (library not in roles or role.rank > roles[library].rank):
                    roles[library] = role
        return roles
