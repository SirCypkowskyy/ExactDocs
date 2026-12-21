from dataclasses import replace

from exactdocs.retrieval.dtos import RoleOut
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import InstanceRoles
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders
from exactdocs.retrieval.use_cases._providers._binding import RoleBindings


async def role_out(providers: AiProviders, bindings: RoleBindings, role: ModelRole) -> RoleOut:
    """Describe one instance role: its model, its thinking level and whether it can take it.

    Args:
        providers: The instance's AI configuration.
        bindings: The instance snapshot including stored thinking levels.
        role: The role.

    Returns:
        The role.
    """
    roles = bindings.roles
    binding = bindings.get(role)
    exists = binding is not None and await providers.profile(binding.ref.profile) is not None
    thinking = roles.thinking(role) if binding is None else binding.thinking
    return RoleOut(
        role=role,
        model=None if binding is None else str(binding.ref),
        source=None if binding is None else binding.source,
        profile_exists=exists,
        thinking=thinking,
        own_thinking=roles.thinking(role),
        thinking_configured=providers.roles.thinking(role) is not None,
        thinking_unsupported=(
            await providers.thinking_problem(binding) if binding is not None and exists else None
        ),
    )


def without_thinking(roles: InstanceRoles) -> InstanceRoles:
    """Drop the instance's thinking levels, keeping its models.

    Args:
        roles: The roles.

    Returns:
        The same models with no level.
    """
    return replace(roles, llm_thinking=None, judge_thinking=None)
