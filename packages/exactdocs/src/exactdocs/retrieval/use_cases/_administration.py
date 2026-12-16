"""Provider administration's driving ports, built on one resolved AI configuration."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.models import InstanceRoles, ProviderProfile
from exactdocs.retrieval.ports.driven import (
    LibraryModes,
    ModelFactory,
    ProviderProfiles,
    RoleThinkingLevels,
    SecretBox,
)
from exactdocs.retrieval.ports.driving import (
    CheckProvider,
    CheckRoles,
    DeleteProvider,
    GetProvider,
    ListProviders,
    ListRoles,
    SaveProvider,
    SetRoleThinking,
)
from exactdocs.retrieval.use_cases._providers import (
    AiProviders,
    CheckProviderUseCase,
    CheckRolesUseCase,
    DeleteProviderUseCase,
    GetProviderUseCase,
    ListProvidersUseCase,
    ListRolesUseCase,
    SaveProviderUseCase,
    SetRoleThinkingUseCase,
    provider_configuration,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderAdministration:
    """The resolved AI configuration and the eight ports that administer its providers.

    ``RetrievalModule.build`` takes them from here, so the builder names one module for the
    configuration and its ports instead of nine.
    """

    providers: AiProviders
    """The instance's AI configuration: searches and every port below read it."""
    list_providers: ListProviders
    """Every AI provider profile, without secrets."""
    get_provider: GetProvider
    """One AI provider profile."""
    save_provider: SaveProvider
    """Creates or replaces a profile over the REST API, its key sealed."""
    delete_provider: DeleteProvider
    """Deletes a stored profile."""
    check_provider: CheckProvider
    """One minimal call per role that uses a profile."""
    check_roles: CheckRoles
    """One minimal call per instance role (``exactdocs ai check``)."""
    list_roles: ListRoles
    """The instance's roles."""
    set_role_thinking: SetRoleThinking
    """Sets an instance role's thinking level over the REST API (#421)."""

    @classmethod
    def of(
        cls,
        *,
        configured: Sequence[ProviderProfile],
        stored: ProviderProfiles | None,
        roles: InstanceRoles | None,
        library_modes: LibraryModes,
        factory: ModelFactory | None,
        box: SecretBox | None,
        thinking_levels: RoleThinkingLevels | None,
    ) -> Self:
        """Resolve the configuration once and build the ports on it.

        Args:
            configured: Profiles from the environment and configuration file.
            stored: Profiles managed over REST, when available.
            roles: Instance-wide model roles.
            library_modes: Per-library overrides.
            factory: Builds models in processes that can call them.
            box: Seals API keys in processes that can store them.
            thinking_levels: Role settings managed over REST, when available.

        Returns:
            The configuration and its eight ports.
        """
        providers = provider_configuration(
            configured=configured,
            stored=stored,
            roles=roles,
            library_modes=library_modes,
            factory=factory,
            box=box,
            thinking_levels=thinking_levels,
        )
        return cls(
            providers=providers,
            list_providers=ListProvidersUseCase(providers=providers),
            get_provider=GetProviderUseCase(providers=providers),
            save_provider=SaveProviderUseCase(providers=providers),
            delete_provider=DeleteProviderUseCase(providers=providers),
            check_provider=CheckProviderUseCase(providers=providers),
            check_roles=CheckRolesUseCase(providers=providers),
            list_roles=ListRolesUseCase(providers=providers),
            set_role_thinking=SetRoleThinkingUseCase(providers=providers),
        )
