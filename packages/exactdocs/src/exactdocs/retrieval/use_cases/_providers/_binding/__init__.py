"""The model a role resolves to for a library."""

from exactdocs.retrieval.use_cases._providers._binding._record import RoleBinding
from exactdocs.retrieval.use_cases._providers._binding._resolve import bind_role
from exactdocs.retrieval.use_cases._providers._binding._snapshot import RoleBindings

__all__ = ["RoleBinding", "RoleBindings", "bind_role"]
