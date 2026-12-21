"""What a role decision reads, inside the caller's write turn.

The stored rules, the accounts and every origin's memberships make the
``RoleSnapshot`` that ``sign_in_role`` and a rule's ``RecomputeRoles`` decide on.
"""

import json
from datetime import datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.identity.adapters.driven.sqlite._account_rows import as_account
from exactdocs.identity.adapters.driven.sqlite._tables import (
    account_groups,
    account_roles,
    accounts,
    external_identities,
    origin,
    role_rules,
)
from exactdocs.identity.models import (
    AccountId,
    ExternalIdentity,
    Memberships,
    Role,
    RoleRule,
    RoleSnapshot,
    RuleGrant,
    RuleSource,
    SignInRules,
    sign_in_role,
)


async def stored_rules(connection: AsyncConnection) -> list[RoleRule]:
    """Read the stored rules in a transaction.

    Args:
        connection: The current transaction.

    Returns:
        The stored rules, oldest first.
    """
    rows = await connection.execute(select(role_rules).order_by(role_rules.c.id))
    return [as_role_rule(row) for row in rows]


def as_role_rule(row: Row[Any]) -> RoleRule:
    """Read a stored rule.

    Args:
        row: Its row.

    Returns:
        The rule.
    """
    return RoleRule(
        id=row.id,
        provider=row.provider,
        source=RuleSource(row.source),
        value=row.value,
        grant=RuleGrant(row.grant),
        libraries=None if row.libraries is None else frozenset(json.loads(row.libraries)),
        created_by=None if row.created_by is None else AccountId(row.created_by),
        created_at=datetime.fromisoformat(row.created_at),
    )


async def authorized_role(
    connection: AsyncConnection,
    identity: ExternalIdentity,
    groups: frozenset[str],
    roles: frozenset[str],
    policy: SignInRules,
) -> Role:
    """Read the signing account and the enabled admins in the current write turn.

    Args:
        connection: Transaction holding the write turn.
        identity: Proposed link.
        groups: Updated groups.
        roles: Updated provider role values.
        policy: Sign-in configuration or a fixed provider role.

    Returns:
        Account role for this write.
    """
    rows = await connection.execute(
        select(accounts).where(
            or_(
                accounts.c.id == identity.account_id,
                and_(accounts.c.role == Role.ADMIN.value, accounts.c.disabled_at.is_(None)),
            )
        )
    )
    found = Memberships(provider=identity.provider, groups=groups, roles=roles)
    snapshot = RoleSnapshot(
        stored=tuple(await stored_rules(connection)) if policy.fixed is None else (),
        accounts=tuple(map(as_account, rows)),
        memberships={identity.account_id: found},
    )
    return sign_in_role(snapshot, identity.account_id, policy)


async def origin_memberships(connection: AsyncConnection) -> dict[AccountId, Memberships]:
    """Collect all origin memberships in the caller's transaction.

    Args:
        connection: The current read or write turn.

    Returns:
        Memberships by account.
    """
    links = (
        await connection.execute(
            select(external_identities.c.account_id, external_identities.c.provider).where(origin)
        )
    ).all()
    groups = (await connection.execute(select(account_groups))).all()
    roles = (await connection.execute(select(account_roles))).all()
    found: dict[AccountId, tuple[str, set[str], set[str]]] = {
        AccountId(row.account_id): (row.provider, set(), set()) for row in links
    }
    for rows, slot in ((groups, 1), (roles, 2)):
        for row in rows:
            if (entry := found.get(AccountId(row.account_id))) is not None:
                entry[slot].add(row.name)
    return {
        account: Memberships(provider=provider, groups=frozenset(names), roles=frozenset(values))
        for account, (provider, names, values) in found.items()
    }
