from dataclasses import dataclass, replace

from exactdocs.retrieval.dtos import RoleOut, SetRoleThinkingCommand
from exactdocs.retrieval.errors import RoleConfiguredError, RoleTakesNoThinkingError
from exactdocs.retrieval.kinds import THINKING_ROLES
from exactdocs.retrieval.models import LibraryAi
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders
from exactdocs.retrieval.use_cases._providers._roles import role_out, without_thinking


@dataclass(frozen=True, slots=True, kw_only=True)
class SetRoleThinkingUseCase:
    """Implements ``ports.driving.SetRoleThinking``."""

    providers: AiProviders
    """The instance's AI configuration."""

    async def __call__(self, command: SetRoleThinkingCommand) -> RoleOut:
        """Check the level against the role's model, then store it.

        Args:
            command: The role and its level.

        Returns:
            The role as it is now.

        Raises:
            RoleTakesNoThinkingError: The role is not ``llm`` or ``judge``.
            RoleConfiguredError: Its level is set in the environment or the configuration file.
        """
        role = command.role
        if role not in THINKING_ROLES:
            raise RoleTakesNoThinkingError(role.value)
        if self.providers.roles.thinking(role) is not None:
            raise RoleConfiguredError(role.value)
        field_name = f"{role.value}_thinking"
        bindings = await self.providers.with_stored_thinking(None)
        roles = replace(bindings.roles, **{field_name: command.thinking})
        if command.thinking is not None:  # only the level being set is checked
            only = replace(without_thinking(roles), **{field_name: command.thinking})
            await self.providers.refuse_unsupported_thinking(only, LibraryAi())
        await self.providers.thinking_levels.save(role, command.thinking)
        return await role_out(self.providers, replace(bindings, roles=roles), role)
