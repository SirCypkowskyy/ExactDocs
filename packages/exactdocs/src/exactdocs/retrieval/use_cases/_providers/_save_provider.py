from dataclasses import dataclass

from exactdocs.retrieval.dtos import ProviderOut, SaveProviderCommand
from exactdocs.retrieval.errors import (
    InvalidProviderError,
    ProviderExistsError,
    ProviderReadOnlyError,
    ProviderUnsupportedError,
    SecretKeyRequiredError,
)
from exactdocs.retrieval.models import KeySource
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders
from exactdocs.retrieval.use_cases._providers._profiles import profile_from, provider_out


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveProviderUseCase:
    """Implements ``ports.driving.SaveProvider``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self, command: SaveProviderCommand) -> ProviderOut:
        """Validate the profile, seal its key, store it.

        Args:
            command: The profile.

        Returns:
            The stored profile, without its key.

        Raises:
            ProviderReadOnlyError: A configured profile has the name.
            ProviderExistsError: ``create`` and a stored profile has the name.
            SecretKeyRequiredError: A key was sent and nothing can seal it.
            InvalidProviderError: The profile is not valid for its kind.
            ProviderUnsupportedError: This installation cannot call it.
        """
        providers = self.providers
        if providers.configured_profile(command.name) is not None:
            raise ProviderReadOnlyError(command.name)
        existing = await providers.stored.get(command.name)
        if command.create and existing is not None:
            raise ProviderExistsError(command.name)
        key, sealed = KeySource.NONE, None
        if command.api_key is not None:
            plaintext = command.api_key.get_secret_value().strip()
            if not plaintext:
                raise InvalidProviderError(command.name, "the key is empty")
            if providers.box is None:
                raise SecretKeyRequiredError
            key, sealed = KeySource.SEALED, providers.box.seal(plaintext)
        elif command.keep_key and existing is not None and existing.key is KeySource.SEALED:
            key, sealed = KeySource.SEALED, existing.sealed_key
        profile = profile_from(command, key, sealed)
        kept = command.api_key is None and key is KeySource.SEALED
        if kept and existing is not None and not existing.same_endpoint(profile):
            # The stored key never follows a profile to another endpoint.
            reason = "its endpoint changed: send api_key again (or keep_key false)"
            raise InvalidProviderError(command.name, reason)
        if (reason := providers.factory.unsupported(profile)) is not None:
            raise ProviderUnsupportedError(profile.name, reason)
        await providers.stored.save(profile)
        return provider_out(providers, profile)
