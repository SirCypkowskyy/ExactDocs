"""The mode rules, and the default mode of each account."""

import json
from dataclasses import dataclass

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._modes._rule_rows import rule_of, stored_modes
from exactdocs.retrieval.adapters.driven.sqlite._tables import account_modes, mode_rules
from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import ModeRule, RetrievalMode


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteModeSettings:
    """Implements ``ports.driven.ModeSettings`` in the mode rules' and account modes' tables."""

    engine: AsyncEngine
    """The application database."""

    async def rules(self) -> list[ModeRule]:
        """Read every stored rule; a mode this build does not know is left out of its rule.

        Returns:
            The rules, roles before groups, each kind sorted by subject; a rule left with no
            known mode is skipped.
        """
        async with self.engine.connect() as connection:
            rows = (await connection.execute(select(mode_rules))).all()
        found = [
            ModeRule(kind=ModeRuleKind(row.kind), subject=row.subject, modes=modes)
            for row in rows
            if row.kind in ModeRuleKind and (modes := stored_modes(row.modes))
        ]
        return sorted(found, key=lambda rule: (rule.kind is ModeRuleKind.GROUP, rule.subject))

    async def save_rule(self, rule: ModeRule) -> None:
        """Replace the rule of the role or group.

        Args:
            rule: The rule.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(rule_of(rule.kind, rule.subject))
            await connection.execute(
                insert(mode_rules).values(
                    kind=rule.kind.value,
                    subject=rule.subject,
                    modes=json.dumps(sorted(mode.value for mode in rule.modes)),
                )
            )

    async def remove_rule(self, kind: ModeRuleKind, subject: str) -> bool:
        """Delete the rule of a role or a group.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.

        Returns:
            Whether there was one.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            return (await connection.execute(rule_of(kind, subject))).rowcount > 0

    async def account_mode(self, account: str) -> RetrievalMode | None:
        """Read an account's own default mode; one this build does not know counts as unset.

        Args:
            account: The account's ID.

        Returns:
            The mode, or ``None``.
        """
        statement = select(account_modes.c.mode).where(account_modes.c.account_id == account)
        async with self.engine.connect() as connection:
            text = (await connection.execute(statement)).scalar_one_or_none()
        return RetrievalMode(text) if text in RetrievalMode else None

    async def set_account_mode(self, account: str, mode: RetrievalMode | None) -> None:
        """Replace an account's row; no mode deletes it.

        Args:
            account: The account's ID.
            mode: The mode, or ``None``.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(
                delete(account_modes).where(account_modes.c.account_id == account)
            )
            if mode is not None:
                await connection.execute(
                    insert(account_modes).values(account_id=account, mode=mode.value)
                )
