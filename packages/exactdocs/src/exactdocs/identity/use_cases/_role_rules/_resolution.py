"""How rules, grants and groups resolve to a role."""

from collections.abc import Collection, Iterable

from exactdocs.identity.constants import ROLE_RULES_ACTION
from exactdocs.identity.dtos import ExternalTokenIdentity
from exactdocs.identity.errors import LastOperatorError, NotAnOperatorError
from exactdocs.identity.models import (
    AccountId,
    ExternalClaims,
    LibraryGrant,
    LibraryRole,
    Memberships,
    Role,
    RoleSnapshot,
    SignInPolicy,
    SignInRules,
    instance_role_by_rules,
    keeps_an_enabled_admin,
)
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    LibraryGrantRepository,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules


def sign_in_rules(
    rules: RoleRules | None, policy: SignInPolicy, claims: ExternalClaims
) -> SignInRules:
    """Capture only static policy before the repository takes its write turn.

    Args:
        rules: Configured and stored role sources.
        policy: Provider policy.
        claims: Verified claims.

    Returns:
        Configured rules, or the provider role when no rule store is used.
    """
    if rules is None:
        return SignInRules(fixed=policy.role_for(claims.groups))
    return SignInRules(configured=tuple(rules.configured()), policies=rules.policies)


async def policy_role(
    rules: RoleRules | None, policy: SignInPolicy, claims: ExternalClaims
) -> Role:
    """Return the account role a provider's claims give: its ``admin_groups`` and the rules.

    Args:
        rules: The role rules in force; ``None`` for ``admin_groups`` alone.
        policy: The provider's policy.
        claims: The validated claims.

    Returns:
        ``admin`` or ``user``.
    """
    if rules is None:
        return policy.role_for(claims.groups)
    return await rules.instance_role(
        Memberships(
            provider=policy.name, groups=policy.stored_groups(claims.groups), roles=claims.roles
        )
    )


async def caller_memberships(
    accounts: AccountRepository,
    externals: ExternalIdentityRepository,
    account_id: str,
    external_identity: ExternalTokenIdentity | None,
) -> tuple[bool, Memberships] | None:
    """Return whether a caller is an operator, and its memberships, if it may act at all.

    OAuth requests use only their verified token's policy role, groups and roles, without
    reading stored web-account state; others use the stored account's.

    Args:
        accounts: Where accounts are stored.
        externals: The links of external accounts, for their memberships.
        account_id: The account.
        external_identity: The verified caller of this OAuth request, if any.

    Returns:
        Operator or not, and the memberships; ``None`` for a disabled account, a missing
        linked account or an unknown ordinary caller.
    """
    account = await accounts.get_by_id(AccountId(account_id))
    if external_identity is not None:
        if (
            external_identity.account.id != account_id
            or (account is None and external_identity.linked)
            or (account is not None and account.is_disabled)
        ):
            return None
        return external_identity.account.role is Role.ADMIN, external_identity.memberships
    if account is None or account.is_disabled:
        return None
    return account.is_operator, await externals.memberships_of(account.id)


async def library_roles(
    *,
    accounts: AccountRepository,
    externals: ExternalIdentityRepository,
    grants: LibraryGrantRepository,
    account_id: str,
    libraries: Collection[str],
    external_identity: ExternalTokenIdentity | None = None,
    rules: RoleRules | None = None,
) -> dict[str, LibraryRole]:
    """Work out an account's effective role on each library: the highest one it holds.

    An operator is ``creator`` of every library, so a library whose creator is gone, or that
    no grant was ever made on, can still be managed. OAuth requests use only their verified
    token's policy role and mapped groups, without writing them over stored web-account state.
    Disabled accounts, missing linked accounts and unknown ordinary callers hold no roles.

    Args:
        accounts: Where accounts are stored.
        externals: The links of external accounts, for their groups.
        grants: Who holds which role on which library.
        account_id: The account.
        libraries: Library IDs; compared lower-case.
        external_identity: The verified caller and groups of this OAuth request, if any.
        rules: The role rules in force; ``None`` for none.

    Returns:
        The role on each library the account has one on, by lower-case library ID.
    """
    wanted = {library.casefold() for library in libraries}
    caller = await caller_memberships(accounts, externals, account_id, external_identity)
    if caller is None:
        return {}
    operator, memberships = caller
    if operator:
        return dict.fromkeys(wanted, LibraryRole.CREATOR)
    held: dict[str, list[LibraryGrant]] = {}
    for grant in await grants.matching(
        wanted, account_id=AccountId(account_id), groups=memberships.groups
    ):
        held.setdefault(grant.library, []).append(grant)
    roles = {library: role for library, found in held.items() if (role := effective_role(found))}
    if rules is not None:
        for library, role in (await rules.library_roles(memberships, wanted)).items():
            if library not in roles or role.rank > roles[library].rank:
                roles[library] = role
    return roles


def effective_role(grants: Iterable[LibraryGrant]) -> LibraryRole | None:
    """Return the highest role of the grants.

    Args:
        grants: The grants that apply to one account on one library.

    Returns:
        The highest role, or ``None`` without a grant.
    """
    return max((grant.role for grant in grants), key=lambda role: role.rank, default=None)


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
