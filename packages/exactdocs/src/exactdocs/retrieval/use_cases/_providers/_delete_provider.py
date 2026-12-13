from dataclasses import dataclass

from exactdocs.retrieval.dtos import ProviderNameQuery
from exactdocs.retrieval.errors import (
    ProviderInUseError,
    ProviderReadOnlyError,
    UnknownProviderError,
)
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteProviderUseCase:
    """Implements ``ports.driving.DeleteProvider``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self, command: ProviderNameQuery) -> None:
        """Delete a stored profile no instance role uses.

        A library override naming it stops resolving (that role is then not configured for the
        library) until the profile exists again.

        Args:
            command: Its name.

        Raises:
            ProviderReadOnlyError: It is configured in the environment or the file.
            ProviderInUseError: An instance role uses it.
            UnknownProviderError: There is none of that name.
        """
        if self.providers.configured_profile(command.name) is not None:
            raise ProviderReadOnlyError(command.name)
        if roles := self.providers.roles_using(command.name):
            raise ProviderInUseError(command.name, [r.value for r in roles])
        if not await self.providers.stored.delete(command.name):
            raise UnknownProviderError(command.name)
        await self.providers.factory.release(command.name)
