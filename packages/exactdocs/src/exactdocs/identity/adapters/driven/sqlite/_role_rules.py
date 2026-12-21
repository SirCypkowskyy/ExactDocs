"""The stored role rules, and the account roles a rule change decides."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._account_rows import as_account
from exactdocs.identity.adapters.driven.sqlite._snapshots import (
    as_role_rule,
    origin_memberships,
    stored_rules,
)
from exactdocs.identity.adapters.driven.sqlite._stamps import to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import (
    accounts,
    external_identities,
    origin,
    role_rules,
)
from exactdocs.identity.constants import ACCOUNTS_PER_QUERY
from exactdocs.identity.models import AccountId, Role, RoleRule, RoleSnapshot
from exactdocs.identity.ports.driven import RecomputeRoles


async def _set_roles(connection: AsyncConnection, roles: Mapping[AccountId, Role]) -> None:
    """Write roles for origin accounts only.

    Args:
        connection: The current write turn.
        roles: The changes the domain approved.
    """
    external = (
        select(external_identities.c.account_id)
        .where(external_identities.c.account_id == accounts.c.id, origin)
        .exists()
    )
    for role in Role:
        ids = sorted(account for account, wanted in roles.items() if wanted is role)
        for start in range(0, len(ids), ACCOUNTS_PER_QUERY):
            await connection.execute(
                update(accounts)
                .where(
                    accounts.c.id.in_(ids[start : start + ACCOUNTS_PER_QUERY]),
                    accounts.c.role != role.value,
                    external,
                )
                .values(role=role.value)
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteRoleRuleRepository:
    """Implements ``ports.driven.RoleRuleRepository`` (SQLite and PostgreSQL)."""

    engine: AsyncEngine
    """The database engine."""

    async def stored(self) -> list[RoleRule]:
        """Return every stored rule, oldest first.

        Returns:
            The rules.
        """
        async with self.engine.connect() as connection:
            return await stored_rules(connection)

    async def _apply_rule_roles(
        self, connection: AsyncConnection, recompute: RecomputeRoles | None
    ) -> None:
        """Apply the domain decision before releasing the write turn.

        Args:
            connection: The transaction that just changed a rule.
            recompute: The decision for an instance rule.
        """
        if recompute is not None:
            stored = await stored_rules(connection)
            rows = await connection.execute(select(accounts))
            roles = recompute(
                RoleSnapshot(
                    stored=tuple(stored),
                    accounts=tuple(map(as_account, rows)),
                    memberships=await origin_memberships(connection),
                )
            )
            await _set_roles(connection, roles)

    async def add(self, rule: RoleRule, *, recompute: RecomputeRoles | None) -> bool:
        """Store a rule unless its provider has the same source and grant stored.

        Checked and stored in one ``begin_immediate`` transaction (SQLite's write lock; on
        PostgreSQL the shared writers' lock), so two concurrent adds store one rule.

        Args:
            rule: The rule.
            recompute: Decide account roles in this write turn, or ``None`` for a library rule.

        Returns:
            Whether it was stored.
        """
        libraries = None if rule.libraries is None else json.dumps(sorted(rule.libraries))
        same = select(role_rules.c.id).where(
            role_rules.c.provider == rule.provider,
            role_rules.c.source == rule.source.value,
            role_rules.c.value == rule.value,
            role_rules.c.grant == rule.grant.value,
            role_rules.c.libraries.is_(None)
            if libraries is None
            else role_rules.c.libraries == libraries,
        )
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            if (await connection.execute(same)).first() is not None:
                return False
            await connection.execute(
                insert(role_rules).values(
                    id=rule.id,
                    provider=rule.provider,
                    source=rule.source.value,
                    value=rule.value,
                    grant=rule.grant.value,
                    libraries=libraries,
                    created_by=rule.created_by,
                    created_at=to_stamp(rule.created_at or datetime.now(UTC)),
                )
            )
            await self._apply_rule_roles(connection, recompute)
        return True

    async def remove(self, rule_id: str, *, recompute: RecomputeRoles | None) -> RoleRule | None:
        """Remove a rule.

        Args:
            rule_id: Its ID.
            recompute: Decide account roles in this write turn, or ``None`` for a library rule.

        Returns:
            The rule removed, or ``None``.
        """
        statement = delete(role_rules).where(role_rules.c.id == rule_id).returning(role_rules)
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            row = (await connection.execute(statement)).first()
            if row is None:
                return None
            removed = as_role_rule(row)
            await self._apply_rule_roles(connection, recompute)
            return removed
