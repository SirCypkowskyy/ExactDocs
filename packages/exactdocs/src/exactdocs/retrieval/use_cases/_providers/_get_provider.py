from dataclasses import dataclass

from exactdocs.retrieval.dtos import ProviderNameQuery, ProviderOut
from exactdocs.retrieval.errors import UnknownProviderError
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders
from exactdocs.retrieval.use_cases._providers._profiles import provider_out


@dataclass(frozen=True, slots=True, kw_only=True)
class GetProviderUseCase:
    """Implements ``ports.driving.GetProvider``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self, query: ProviderNameQuery) -> ProviderOut:
        """Read one profile.

        Args:
            query: Its name.

        Returns:
            The profile.

        Raises:
            UnknownProviderError: There is none of that name.
        """
        profile = await self.providers.profile(query.name)
        if profile is None:
            raise UnknownProviderError(query.name)
        return provider_out(self.providers, profile)
