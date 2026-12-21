"""Which retrieval modes can run now, and whether the calling account may use them."""

from typing import Self

from pydantic import ConfigDict

from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModeRegistry, RetrievalMode


class ModeStatusOut(Dto):
    """Whether one retrieval mode can be chosen now, and why not (#731)."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    mode: RetrievalMode
    """The mode."""
    available: bool
    """It can run now: its model roles are configured and, if it needs one, the vector store
    loads."""
    allowed: bool
    """The calling account may use it: no mode rule limits the account, or its role's and
    groups' rules list the mode. `bm25` is always allowed."""
    missing_roles: list[ModelRole]
    """The model roles it needs that are not configured (`embedding`, `llm`); empty when none
    is missing."""
    vector_store: bool = True
    """False: its roles are configured, but the vector store cannot be loaded here."""

    @classmethod
    def all_of(cls, registry: ModeRegistry) -> list[Self]:
        """Describe every mode for one registry.

        Args:
            registry: What can run, and what the calling account may use.

        Returns:
            One entry per mode, in ``RetrievalMode`` order.
        """
        return [
            cls(
                mode=mode,
                available=registry.is_available(mode),
                allowed=registry.is_allowed(mode),
                missing_roles=list(registry.missing_roles(mode)),
                vector_store=not registry.blocked_by_vector_store(mode),
            )
            for mode in RetrievalMode
        ]


class ModesOut(Dto):
    """The retrieval modes the instance can run now, whatever library is searched (#730)."""

    modes: list[RetrievalMode]
    """The modes a search of one library may name: each has a pipeline, the instance's own
    models cover its roles and, if it searches vectors, the vector store loads, and the calling
    account's mode rules allow it (#731). A library with AI off runs fewer, one with models of
    its own may run more."""
