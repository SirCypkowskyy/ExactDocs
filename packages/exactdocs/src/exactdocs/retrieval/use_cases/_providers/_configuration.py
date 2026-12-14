"""Defaults for processes that read configuration without storage or model access."""

from collections.abc import Sequence
from dataclasses import replace

from exactdocs.retrieval.models import InstanceRoles, ProviderProfile
from exactdocs.retrieval.ports.driven import (
    LibraryModes,
    ModelFactory,
    ProviderProfiles,
    RoleThinkingLevels,
    SecretBox,
)
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders


def provider_configuration(
    *,
    configured: Sequence[ProviderProfile],
    stored: ProviderProfiles | None,
    roles: InstanceRoles | None,
    library_modes: LibraryModes,
    factory: ModelFactory | None,
    box: SecretBox | None,
    thinking_levels: RoleThinkingLevels | None,
) -> AiProviders:
    """Resolve missing ports once for both searches and provider administration.

    Args:
        configured: Profiles from the environment and configuration file.
        stored: Profiles managed over REST, when available.
        roles: Instance-wide model roles.
        library_modes: Per-library overrides.
        factory: Builds models in processes that can call them.
        box: Seals API keys in processes that can store them.
        thinking_levels: Role settings managed over REST, when available.

    Returns:
        A snapshot of configured profiles with live access to the supplied stores.
    """
    defaults = AiProviders(
        configured_profiles=tuple(configured), library_modes=library_modes, box=box
    )
    return replace(
        defaults,
        stored=stored or defaults.stored,
        roles=roles or defaults.roles,
        factory=factory or defaults.factory,
        thinking_levels=thinking_levels or defaults.thinking_levels,
    )
