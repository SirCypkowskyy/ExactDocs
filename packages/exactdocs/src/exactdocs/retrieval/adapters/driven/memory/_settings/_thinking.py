"""The thinking level of each chat model role, in a dict."""

from dataclasses import dataclass, field

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ThinkingLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryRoleThinkingLevels:
    """Implements ``ports.driven.RoleThinkingLevels`` in a dict."""

    stored: dict[ModelRole, ThinkingLevel] = field(default_factory=dict)
    """Level by role."""

    async def levels(self) -> dict[ModelRole, ThinkingLevel]:
        """Read every stored level.

        Returns:
            A copy of them.
        """
        return dict(self.stored)

    async def save(self, role: ModelRole, level: ThinkingLevel | None) -> None:
        """Store a role's level, or clear it.

        Args:
            role: The role.
            level: The level, or ``None``.
        """
        if level is None:
            self.stored.pop(role, None)
        else:
            self.stored[role] = level
