"""Resolve the model a role uses for a library."""

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import InstanceRoles, LibraryAi, RoleSource
from exactdocs.retrieval.use_cases._providers._binding._record import RoleBinding


def bind_role(role: ModelRole, instance: InstanceRoles, library: LibraryAi) -> RoleBinding | None:
    """Resolve the model a role uses: the library's, else the instance's (the judge: else ``llm``).

    The thinking level resolves the same way, on its own: the library's level for the role, else
    the instance's; a judge that is the ``llm`` role with no level of its own thinks as the
    ``llm`` role does.

    Args:
        role: The role.
        instance: The instance's roles.
        library: The library's overrides (the default ones outside any library).

    Returns:
        The binding, or ``None`` when the role is not set or the library has AI off.
    """
    if not library.enabled:
        return None
    thinking = library.thinking(role) or instance.thinking(role)
    if (own := library.override(role)) is not None:
        return RoleBinding(role=role, ref=own, source=RoleSource.LIBRARY, thinking=thinking)
    if (set_ := instance.explicit(role)) is not None:
        return RoleBinding(role=role, ref=set_, source=RoleSource.INSTANCE, thinking=thinking)
    if role is ModelRole.JUDGE and (llm := bind_role(ModelRole.LLM, instance, library)):
        return RoleBinding(
            role=role, ref=llm.ref, source=RoleSource.LLM, thinking=thinking or llm.thinking
        )
    return None
