from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ThinkingLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class NoStoredThinking:
    """Implements ``ports.driven.RoleThinkingLevels`` for a process that stores none."""

    async def levels(self) -> Mapping[ModelRole, ThinkingLevel]:
        """Read nothing.

        Returns:
            No level.
        """
        return {}

    async def save(self, role: ModelRole, level: ThinkingLevel | None) -> None:
        """Store nothing: such a process serves no REST API.

        Args:
            role: The role.
            level: The level.
        """
        del role, level
