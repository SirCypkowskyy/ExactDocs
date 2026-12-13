from exactdocs.retrieval.models import InstanceRoles, LibraryAi, ModelRole, RoleBinding, bind_role


def bound_roles(roles: InstanceRoles, ai: LibraryAi) -> list[RoleBinding]:
    """Resolve all roles from one snapshot in declaration order.

    Args:
        roles: Instance models and any thinking levels the caller needs.
        ai: Library overrides, empty for an instance-wide lookup.

    Returns:
        One binding per role that is set, including the judge's fallback to the LLM.
    """
    return [binding for role in ModelRole if (binding := bind_role(role, roles, ai)) is not None]
