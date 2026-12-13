from dataclasses import dataclass

from exactdocs.retrieval.models import LibraryAi, ModelRole
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders


@dataclass(frozen=True, slots=True, kw_only=True)
class ProfileModelRoles:
    """Implements ``ports.driven.ModelRoles`` over the instance's profiles, roles and overrides.

    A role counts when it resolves (the library's override, else the instance's; the judge else
    the LLM) to a profile that exists. A library with AI off has none.
    """

    providers: AiProviders
    """The profiles, the roles and the overrides."""

    async def configured(self, library: str, ai: LibraryAi | None = None) -> frozenset[ModelRole]:
        """Resolve every role for the library.

        Args:
            library: The library ID, any letter case.
            ai: Overrides about to be stored; ``None`` reads the stored ones.

        Returns:
            The roles its searches may use.
        """
        if ai is None:
            ai = await self.providers.library_modes.ai_of(library)
        return await self.providers.configured_roles(ai)
