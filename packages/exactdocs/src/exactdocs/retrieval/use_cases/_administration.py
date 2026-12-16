"""Provider administration's driving ports, built on one resolved AI configuration."""

from dataclasses import dataclass
from typing import Self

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
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderAdministration:
    """The eight ports that administer the instance's AI providers and roles.

    ``RetrievalModule.administration`` holds them, so the builder names one module for the ports
    instead of eight.
    """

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
    def over(cls, providers: AiProviders) -> Self:
        """Build the ports on one resolved AI configuration.

        Args:
            providers: The instance's AI configuration, which searches read too.

        Returns:
            The eight ports.
        """
        return cls(
            list_providers=ListProvidersUseCase(providers=providers),
            get_provider=GetProviderUseCase(providers=providers),
            save_provider=SaveProviderUseCase(providers=providers),
            delete_provider=DeleteProviderUseCase(providers=providers),
            check_provider=CheckProviderUseCase(providers=providers),
            check_roles=CheckRolesUseCase(providers=providers),
            list_roles=ListRolesUseCase(providers=providers),
            set_role_thinking=SetRoleThinkingUseCase(providers=providers),
        )
