"""The thinking levels of the instance's roles."""

from dataclasses import dataclass

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._modes._thinking_rows import stored_thinking
from exactdocs.retrieval.adapters.driven.sqlite._tables import role_settings
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ThinkingLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteRoleThinkingLevels:
    """Implements ``ports.driven.RoleThinkingLevels`` in ``retrieval_role_settings``."""

    engine: AsyncEngine
    """The application database."""

    async def levels(self) -> dict[ModelRole, ThinkingLevel]:
        """Read every stored level; a role or a level this build does not know is skipped.

        Returns:
            Each role's level.
        """
        async with self.engine.connect() as connection:
            rows = (await connection.execute(select(role_settings))).all()
        return {
            ModelRole(row.role): level
            for row in rows
            if row.role in ModelRole and (level := stored_thinking(row.thinking)) is not None
        }

    async def save(self, role: ModelRole, level: ThinkingLevel | None) -> None:
        """Replace a role's row; no level deletes it.

        Args:
            role: The role.
            level: The level, or ``None``.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(
                delete(role_settings).where(role_settings.c.role == role.value)
            )
            if level is not None:
                await connection.execute(
                    insert(role_settings).values(role=role.value, thinking=level.value)
                )
