"""Resolve one role or all roles against the same snapshot."""

from dataclasses import dataclass

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import InstanceRoles, LibraryAi
from exactdocs.retrieval.use_cases._providers._binding._record import RoleBinding
from exactdocs.retrieval.use_cases._providers._binding._resolve import bind_role


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleBindings:
    """A snapshot for a lookup, a model call or a proposed settings change."""

    roles: InstanceRoles
    """Instance models with the thinking levels relevant to the operation."""
    ai: LibraryAi
    """Current or proposed library overrides, empty for an instance-wide lookup."""

    def get(self, role: ModelRole) -> RoleBinding | None:
        """Resolve a role, including the judge's fallback to the LLM.

        Args:
            role: The requested role.

        Returns:
            Its binding, or ``None`` when unset or AI is off.
        """
        return bind_role(role, self.roles, self.ai)

    def all(self) -> list[RoleBinding]:
        """Resolve the roles in declaration order.

        Returns:
            One binding per role that is set.
        """
        return [binding for role in ModelRole if (binding := self.get(role)) is not None]
