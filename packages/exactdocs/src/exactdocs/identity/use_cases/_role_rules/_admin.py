"""Role rules an operator lists, adds and removes."""

from dataclasses import dataclass
from functools import partial
from uuid import uuid7

from exactdocs.identity.constants import ROLE_RULES_ACTION
from exactdocs.identity.dtos import (
    AddRoleRuleCommand,
    ListRoleRulesQuery,
    RemoveRoleRuleCommand,
    RoleRuleList,
    RoleRuleSummary,
    RuleProviderSummary,
)
from exactdocs.identity.errors import (
    ConfiguredRuleError,
    InvalidRoleRuleError,
    NotAnOperatorError,
    RoleRuleExistsError,
    RulesConfiguredOnlyError,
    UnknownRoleRuleError,
    UnknownSignInProviderError,
)
from exactdocs.identity.models import (
    AccessChange,
    AccessEvent,
    AccountId,
    RoleRule,
    RuleGrant,
    RuleSource,
    SignInRules,
)
from exactdocs.identity.ports.driven import AccessLog, AccountRepository, RecomputeRoles
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._resolution import instance_roles_after_edit
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleAdmin:
    """What the role rule use cases share: the operator check, the log and instance roles."""

    accounts: AccountRepository
    """Where accounts are stored."""
    rules: RoleRules
    """The role rules in force."""
    log: AccessLog
    """The access log, where every rule change goes."""
    clock: Clock
    """The current time."""

    async def operator(self, caller_id: str) -> AccountId:
        """Return the caller, if it is an enabled operator.

        Args:
            caller_id: The caller's account ID.

        Returns:
            Its ID.

        Raises:
            NotAnOperatorError: It is not.
        """
        caller = await self.accounts.get_by_id(AccountId(caller_id))
        if caller is None or caller.is_disabled or not caller.is_operator:
            raise NotAnOperatorError(ROLE_RULES_ACTION)
        return caller.id

    def admin_rule_check(self, rule: RoleRule, actor: AccountId) -> RecomputeRoles | None:
        """Bind the static inputs to the domain check for the repository.

        Args:
            rule: Rule being added or removed.
            actor: Operator to recheck during the write.

        Returns:
            A role check for instance rules, otherwise None.
        """
        if rule.grant is not RuleGrant.INSTANCE_ADMIN:
            return None
        return partial(
            instance_roles_after_edit,
            policy=SignInRules(
                configured=tuple(self.rules.configured()), policies=self.rules.policies
            ),
            provider=rule.provider,
            actor=actor,
        )

    async def record(self, change: AccessChange, rule: RoleRule, actor: str) -> None:
        """Log a rule change.

        Args:
            change: ``rule_added`` or ``rule_removed``.
            rule: The rule.
            actor: Who changed it.
        """
        await self.log.record(
            AccessEvent(
                id=str(uuid7()),
                library="",
                at=self.clock.now(),
                actor=AccountId(actor),
                change=change,
                rule=rule,
            )
        )

    async def summary(self, rule: RoleRule) -> RoleRuleSummary:
        """Describe a rule, its creator by username.

        Args:
            rule: The rule.

        Returns:
            Its summary.
        """
        creator = (
            None if rule.created_by is None else await self.accounts.get_by_id(rule.created_by)
        )
        return RoleRuleSummary.from_model(
            rule, created_by=None if creator is None else creator.username.value
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ListRoleRulesUseCase:
    """Implements ``ports.driving.ListRoleRules``."""

    admin: RuleAdmin
    """The operator check and the rules."""

    async def __call__(self, query: ListRoleRulesQuery) -> RoleRuleList:
        """List every rule and the providers rules can name, if the caller is an operator.

        Args:
            query: Who asks.

        Returns:
            The rules, configured ones first, and the providers.
        """
        await self.admin.operator(query.caller_id)
        policies = self.admin.rules.policies
        return RoleRuleList(
            rules=[await self.admin.summary(rule) for rule in await self.admin.rules.in_force()],
            providers=[
                RuleProviderSummary(
                    name=policy.name,
                    display_name=policy.display_name,
                    github=policy.github,
                    role_claim=policy.reads_roles,
                    configured_rules_only=policy.configured_rules_only,
                )
                for policy in sorted(policies.values(), key=lambda p: p.name)
            ],
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddRoleRuleUseCase:
    """Implements ``ports.driving.AddRoleRule``.

    Library roles and creation follow at the next request. An ``instance_admin`` rule also
    sets the role of every account its provider created now, from the memberships of their latest
    check, so nobody has to sign in again.

    Raises:
        NotAnOperatorError: The caller lacks admin access at authorization or commit.
        LastOperatorError: The edit would leave no enabled admin.
    """

    admin: RuleAdmin
    """The operator check, the rules, the log and instance roles."""

    async def __call__(self, command: AddRoleRuleCommand) -> RoleRuleSummary:
        """Store the rule, apply it to instance roles and log it.

        Args:
            command: Who adds it, and the rule.

        Returns:
            The rule stored.

        Raises:
            UnknownSignInProviderError: No provider of that name is configured.
            RulesConfiguredOnlyError: The provider takes only configured rules (or none can be
                stored).
            InvalidRoleRuleError: The provider cannot have such a source, or the value or the
                libraries cannot match anyone.
            RoleRuleExistsError: The same rule is stored already.
        """
        actor = await self.admin.operator(command.caller_id)
        rules = self.admin.rules
        policy = rules.policies.get(command.provider)
        if policy is None:
            raise UnknownSignInProviderError
        if policy.configured_rules_only or rules.stored is None:
            raise RulesConfiguredOnlyError(policy.name)
        source = RuleSource(command.source)
        if source in {RuleSource.GITHUB_ORG, RuleSource.GITHUB_TEAM} and not policy.github:
            msg = "GitHub organizations and teams need a GitHub provider"
            raise InvalidRoleRuleError(msg)
        if source is RuleSource.ROLE and not policy.reads_roles:
            msg = f"sign-in provider {policy.name!r} reads no role_claim"
            raise InvalidRoleRuleError(msg)
        github = source in {RuleSource.GITHUB_ORG, RuleSource.GITHUB_TEAM}
        rule = RoleRule(
            id=uuid7().hex,
            provider=policy.name,
            source=source,
            value=command.value.casefold() if github else command.value,
            grant=RuleGrant(command.grant),
            libraries=None
            if command.libraries is None
            else frozenset(library.casefold() for library in command.libraries),
            created_by=actor,
            created_at=self.admin.clock.now(),
        )
        check_roles = self.admin.admin_rule_check(rule, actor)
        if not await rules.stored.add(rule, recompute=check_roles):
            raise RoleRuleExistsError
        await self.admin.record(AccessChange.RULE_ADDED, rule, actor)
        return await self.admin.summary(rule)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveRoleRuleUseCase:
    """Implements ``ports.driving.RemoveRoleRule``.

    Library roles and creation end at the next request. Removing an ``instance_admin`` rule
    also sets the role of every account its provider created now; it is refused when no enabled
    admin would remain.

    Raises:
        NotAnOperatorError: The caller lacks admin access at authorization or commit.
        LastOperatorError: The edit would leave no enabled admin.
    """

    admin: RuleAdmin
    """The operator check, the rules, the log and instance roles."""

    async def __call__(self, command: RemoveRoleRuleCommand) -> None:
        """Remove the rule, apply that to instance roles and log it.

        Args:
            command: Who removes it, and which.

        Raises:
            ConfiguredRuleError: The rule comes from the configuration file.
            UnknownRoleRuleError: No stored rule has that ID.
        """
        actor = await self.admin.operator(command.caller_id)
        rules = self.admin.rules
        in_force = await rules.in_force()
        rule = next((r for r in in_force if r.id == command.rule_id), None)
        if rule is not None and rule.configured:
            raise ConfiguredRuleError
        if rule is None or rules.stored is None:
            raise UnknownRoleRuleError
        check_roles = self.admin.admin_rule_check(rule, actor)
        if await rules.stored.remove(rule.id, recompute=check_roles) is None:
            raise UnknownRoleRuleError
        await self.admin.record(AccessChange.RULE_REMOVED, rule, actor)
