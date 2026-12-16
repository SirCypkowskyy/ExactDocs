"""The instance role the role rules give an account, decided at the write that changes it."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from exactdocs.identity.constants import DEFAULT_LIBRARY_ROLE_RULE, ROLE_RULES_ACTION
from exactdocs.identity.errors import AccountDisabledError, LastOperatorError, NotAnOperatorError
from exactdocs.identity.models._accounts import Account, AccountId, Role
from exactdocs.identity.models._memberships import Memberships, RuleSource
from exactdocs.identity.models._unsplit import LibraryRole, RoleRule, RuleGrant, SignInPolicy


def default_library_role_rule(role: LibraryRole) -> RoleRule:
    """Return ``[auth].default_library_role`` as a read-only rule matching every account.

    Args:
        role: The default role; only ``viewer`` makes a usable rule.

    Returns:
        The rule, for every library that is not private; building it refuses any other role
        (``InvalidRoleRuleError``).
    """
    return RoleRule(
        id=DEFAULT_LIBRARY_ROLE_RULE,
        provider=None,
        source=RuleSource.EVERYONE,
        value="",
        grant=RuleGrant(role.value),
        configured=True,
    )


def github_rule_targets(
    rules: Iterable[RoleRule], provider: str
) -> tuple[frozenset[str], frozenset[str]]:
    """Return the GitHub organizations and teams the rules of a provider name.

    Args:
        rules: The rules in force.
        provider: The GitHub provider's name.

    Returns:
        The organizations and the ``org/team`` names, case folded.
    """
    mine = [rule for rule in rules if rule.provider == provider]
    return (
        frozenset(r.value.casefold() for r in mine if r.source is RuleSource.GITHUB_ORG),
        frozenset(r.value.casefold() for r in mine if r.source is RuleSource.GITHUB_TEAM),
    )


def instance_role_by_rules(
    rules: Iterable[RoleRule], memberships: Memberships, policies: Mapping[str, SignInPolicy]
) -> Role:
    """Return the account role the rules give these memberships.

    Args:
        rules: The rules in force.
        memberships: The account's provider, groups and roles.
        policies: The configured providers, by name.

    Returns:
        ``admin`` while an ``instance_admin`` rule matches, else ``user``.
    """
    admin = any(
        rule.grant is RuleGrant.INSTANCE_ADMIN and rule.matches(memberships, policies)
        for rule in rules
    )
    return Role.ADMIN if admin else Role.USER


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleSnapshot:
    """Role inputs from one write turn, including any proposed changes."""

    stored: tuple[RoleRule, ...]
    """Stored rules after the proposed edit."""
    accounts: tuple[Account, ...]
    """Affected accounts and the enabled admins who can keep the instance managed."""
    memberships: Mapping[AccountId, Memberships]
    """Origin memberships, including the fresh claims for a sign-in."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInRules:
    """Configured policy only. The repository supplies live stored rules at write time."""

    configured: tuple[RoleRule, ...] = ()
    """Rules from the configuration file."""
    policies: Mapping[str, SignInPolicy] = field(default_factory=dict)
    """How each provider matches claims."""
    fixed: Role | None = None
    """A provider role independent of stored rules, such as a Cloudflare email match."""


def keeps_an_enabled_admin(accounts: Iterable[Account], roles: Mapping[AccountId, Role]) -> bool:
    """Check proposed role replacements against the enabled accounts.

    Args:
        accounts: Accounts to consider.
        roles: Replacements by account ID.

    Returns:
        Whether an enabled operator remains.
    """
    return any(not a.is_disabled and roles.get(a.id, a.role) is Role.ADMIN for a in accounts)


def instance_roles_after_edit(
    snapshot: RoleSnapshot,
    *,
    policy: SignInRules,
    provider: str | None,
    actor: AccountId,
) -> dict[AccountId, Role]:
    """Authorize the editor and compute one indivisible set of role changes.

    Args:
        snapshot: Proposed stored rules and current accounts and memberships.
        policy: Configured rules and provider policies.
        provider: Provider whose rule changed.
        actor: Account requesting the edit.

    Returns:
        New roles for origin accounts at this provider.

    Raises:
        NotAnOperatorError: The editor lost access before acquiring the write turn.
        LastOperatorError: The edit would leave no enabled operator.
    """
    if not any(a.id == actor and not a.is_disabled and a.is_operator for a in snapshot.accounts):
        raise NotAnOperatorError(ROLE_RULES_ACTION)
    rules = (*policy.configured, *snapshot.stored)
    roles = {
        account: instance_role_by_rules(rules, found, policy.policies)
        for account, found in snapshot.memberships.items()
        if found.provider == provider and provider in policy.policies
    }
    if not keeps_an_enabled_admin(snapshot.accounts, roles):
        msg = "changing this rule would leave no enabled admin"
        raise LastOperatorError(msg)
    return roles


def sign_in_role(snapshot: RoleSnapshot, account_id: AccountId, policy: SignInRules) -> Role:
    """Evaluate the provider answer against the rules at the time of the write.

    Args:
        snapshot: Current rules and admins with the proposed origin membership.
        account_id: Account signing in or being revalidated.
        policy: Sign-in configuration or a fixed role for an independent access policy.

    Returns:
        Role to persist and return to the caller.

    Raises:
        AccountDisabledError: A disable won the write turn.
        LastOperatorError: The only enabled operator would lose its role.
    """
    role = (
        policy.fixed
        if policy.fixed is not None
        else instance_role_by_rules(
            (*policy.configured, *snapshot.stored),
            snapshot.memberships[account_id],
            policy.policies,
        )
    )
    current = next((a for a in snapshot.accounts if a.id == account_id), None)
    if current is not None:
        if current.is_disabled:
            raise AccountDisabledError
        if current.is_operator and not keeps_an_enabled_admin(
            snapshot.accounts, {account_id: role}
        ):
            msg = "the provider change would leave no enabled admin"
            raise LastOperatorError(msg)
    return role
