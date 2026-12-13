from dataclasses import dataclass

from exactdocs.retrieval.dtos import ProviderListOut
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders
from exactdocs.retrieval.use_cases._providers._profiles import provider_out


@dataclass(frozen=True, slots=True, kw_only=True)
class ListProvidersUseCase:
    """Implements ``ports.driving.ListProviders``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self) -> ProviderListOut:
        """List every profile.

        Returns:
            The profiles, without keys or header values.
        """
        profiles = await self.providers.profiles()
        return ProviderListOut(providers=[provider_out(self.providers, p) for p in profiles])
