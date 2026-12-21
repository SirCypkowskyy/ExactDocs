"""Fixed role availability for tests and offline runs."""

from dataclasses import dataclass

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import LibraryAi


@dataclass(frozen=True, slots=True, kw_only=True)
class StaticModelRoles:
    """Implements ``ports.driven.ModelRoles`` with a fixed set (tests)."""

    roles: frozenset[ModelRole] = frozenset()
    """The roles that count as configured."""

    async def configured(
        self, library: str | None, ai: LibraryAi | None = None
    ) -> frozenset[ModelRole]:
        """Say which roles are set; the same for every library that has AI on.

        Args:
            library: Library ID or ``None`` for the instance.
            ai: The library's overrides, when they are about to change.

        Returns:
            The fixed set; empty when ``ai`` turns AI off.
        """
        del library
        return self.roles if ai is None or ai.enabled else frozenset()
