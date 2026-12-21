"""The model a role resolved to for one library."""

from dataclasses import dataclass

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelRef, RoleSource, ThinkingLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleBinding:
    """The model one role uses for one library, and where that came from."""

    role: ModelRole
    """The role."""
    ref: ModelRef
    """Its model."""
    source: RoleSource
    """Instance, library override, or the judge's ``llm`` default."""
    thinking: ThinkingLevel | None = None
    """Its thinking level (#421); ``None``: the provider's default."""
