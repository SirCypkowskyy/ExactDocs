from dataclasses import dataclass

from exactdocs.retrieval.dtos import CheckProviderCommand, ModelCheckOut, ModelChecksOut
from exactdocs.retrieval.errors import NothingToCheckError, UnknownProviderError
from exactdocs.retrieval.models import ModelRef
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckProviderUseCase:
    """Implements ``ports.driving.CheckProvider``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self, command: CheckProviderCommand) -> ModelChecksOut:
        """Call the profile once per role that uses it, or once for the model named.

        Args:
            command: The profile, and optionally a role and a model.

        Returns:
            One check per call.

        Raises:
            UnknownProviderError: There is no such profile.
            NothingToCheckError: No model was named and no role uses it.
        """
        if await self.providers.profile(command.name) is None:
            raise UnknownProviderError(command.name)
        if command.role is not None and command.model is not None:
            ref = ModelRef(profile=command.name, model=command.model)
            checks = [await self.providers.check(command.role, ref)]
        else:
            bindings = [b for b in await self.providers.bindings() if b.ref.profile == command.name]
            if not bindings:
                raise NothingToCheckError(command.name)
            checks = [await self.providers.check(b.role, b.ref, b.thinking) for b in bindings]
        return ModelChecksOut(checks=[ModelCheckOut.from_model(c) for c in checks])
