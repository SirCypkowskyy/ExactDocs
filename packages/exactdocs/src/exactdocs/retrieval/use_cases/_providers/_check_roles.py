from dataclasses import dataclass

from exactdocs.retrieval.dtos import ModelCheckOut, ModelChecksOut
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRolesUseCase:
    """Implements ``ports.driving.CheckRoles``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self) -> ModelChecksOut:
        """Call every configured instance role once.

        Returns:
            One check per role that is set.
        """
        checks = [
            await self.providers.check(b.role, b.ref, b.thinking)
            for b in await self.providers.bindings()
        ]
        return ModelChecksOut(checks=[ModelCheckOut.from_model(c) for c in checks])
