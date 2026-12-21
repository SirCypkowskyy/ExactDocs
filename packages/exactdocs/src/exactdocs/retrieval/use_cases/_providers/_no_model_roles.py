from dataclasses import dataclass

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import LibraryAi


@dataclass(frozen=True, slots=True, kw_only=True)
class NoModelRoles:
    """Implements ``ports.driven.ModelRoles`` for an instance with no model configured."""

    async def configured(
        self, library: str | None, ai: LibraryAi | None = None
    ) -> frozenset[ModelRole]:
        """Say that no role is set, for any library.

        Args:
            library: The library searched.
            ai: The library's overrides being checked.

        Returns:
            The empty set: BM25 is the only mode.
        """
        del library, ai
        return frozenset()
