from dataclasses import dataclass

from exactdocs.retrieval.dtos import RoleListOut
from exactdocs.retrieval.models import ModelRole
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders
from exactdocs.retrieval.use_cases._providers._roles import role_out


@dataclass(frozen=True, slots=True, kw_only=True)
class ListRolesUseCase:
    """Implements ``ports.driving.ListRoles``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self) -> RoleListOut:
        """Show each instance role.

        Returns:
            One entry per role, set or not.
        """
        bindings = await self.providers.with_stored_thinking(None)
        return RoleListOut(
            roles=[await role_out(self.providers, bindings, role) for role in ModelRole]
        )
