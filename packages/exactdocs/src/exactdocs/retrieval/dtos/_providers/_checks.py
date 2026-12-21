"""Checking a profile or the roles with one minimal call to each model."""

from typing import Literal, Self

from pydantic import ConfigDict, Field, model_validator

from exactdocs.retrieval.constants._ai import MAX_MODEL_NAME, PROFILE_NAME_PATTERN
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import ModelCheck


class CheckProviderCommand(Dto):
    """Check one profile: the roles that use it, or a model named here."""

    name: str = Field(pattern=PROFILE_NAME_PATTERN)
    """The profile."""
    role: ModelRole | None = None
    """How to call `model`: `llm`/`judge` (a chat turn), `embedding` or `reranker`."""
    model: str | None = Field(default=None, max_length=MAX_MODEL_NAME)
    """A model to check instead of the roles' (needs `role`)."""

    @model_validator(mode="after")
    def _model_with_role(self) -> Self:
        """A model is checked as some role.

        Returns:
            The command.

        Raises:
            ValueError: ``model`` without ``role``, or the reverse.
        """
        if (self.model is None) != (self.role is None):
            message = "name both a role and a model, or neither"
            raise ValueError(message)
        return self


class ModelCheckOut(Dto):
    """One minimal call to a model: whether it answered, how fast, and what."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    role: ModelRole | None
    """The role checked; null for a model named by hand."""
    profile: str
    """The profile called."""
    model: str
    """The model asked for."""
    status: Literal["ok", "error"]
    """`ok` when the call answered as expected."""
    latency_ms: float
    """How long the call took, in milliseconds."""
    served_model: str | None
    """The model the provider says answered."""
    dimensions: int | None
    """An embedding model's vector size."""
    error: str | None
    """Why the call failed; never holds a key."""

    @classmethod
    def from_model(cls, check: ModelCheck) -> Self:
        """Describe a check.

        Args:
            check: The outcome.

        Returns:
            The description.
        """
        return cls(
            role=check.role,
            profile=check.profile,
            model=check.model,
            status="ok" if check.ok else "error",
            latency_ms=round(check.latency_ms, 1),
            served_model=check.served_model,
            dimensions=check.dimensions,
            error=check.error,
        )


class ModelChecksOut(Dto):
    """The checks of a profile, or of every role (`exactdocs ai check`)."""

    checks: list[ModelCheckOut]
    """One per role (or the model named)."""

    @property
    def ok(self) -> bool:
        """Say whether every check passed.

        Returns:
            True when all are `ok` (and there is at least one).
        """
        return bool(self.checks) and all(c.status == "ok" for c in self.checks)
