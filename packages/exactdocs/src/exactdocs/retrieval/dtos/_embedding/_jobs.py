"""An `embed` job's steps: the space, the plan, each batch, the finish, the versions left."""

from datetime import datetime
from typing import Self

from pydantic import Field

from exactdocs.retrieval.constants._indexes import EMBEDDING_INPUT_FORMAT, MAX_EMBEDDING_DIMENSIONS
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.models import EmbeddingSkip, EmbeddingSpace, SpaceState, VectorMetric
from exactdocs_kernel import MAX_NAME


class OpenEmbeddingSpaceCommand(Dto):
    """The embedding model the instance uses now: find its space, or create one for it."""

    profile_kind: str = Field(min_length=1, max_length=MAX_NAME)
    """The provider profile's kind (`openai`, `local`...)."""
    model: str = Field(min_length=1, max_length=MAX_NAME)
    """The embedding model, as the provider names it."""
    dimensions: int = Field(ge=1, le=MAX_EMBEDDING_DIMENSIONS)
    """How many numbers the model's vectors hold."""
    input_format: int = Field(default=EMBEDDING_INPUT_FORMAT, ge=1)
    """What a chunk's embedding is computed from."""


class EmbeddingSpaceOut(Dto):
    """An embedding space: the vectors of one model, never compared with another's."""

    id: int
    """The space's ID; its vectors live in `retrieval_vec_<id>`."""
    profile_kind: str
    """The provider profile's kind."""
    model: str
    """The embedding model."""
    dimensions: int
    """How many numbers each vector holds."""
    metric: VectorMetric
    """How vectors are compared."""
    input_format: int
    """What a chunk's embedding is computed from."""
    state: SpaceState
    """`building`, `active` or `retired`."""
    created_at: datetime
    """When the space was created."""
    activated_at: datetime | None
    """When it became the active space, if it did."""
    created: bool
    """True when this call created the space (the model changed); False when it existed."""

    @classmethod
    def from_model(cls, space: EmbeddingSpace, *, created: bool) -> Self:
        """Map the domain entity.

        Args:
            space: The space.
            created: Whether the call created it.

        Returns:
            The DTO.
        """
        return cls(
            id=space.id,
            profile_kind=space.spec.profile_kind,
            model=space.spec.model,
            dimensions=space.spec.dimensions,
            metric=space.spec.metric,
            input_format=space.spec.input_format,
            state=space.state,
            created_at=space.created_at,
            activated_at=space.activated_at,
            created=created,
        )


class EmbedVersionCommand(Dto):
    """A version to embed with the instance's embedding model (an ``embed`` job)."""

    library: str = Field(min_length=1, max_length=MAX_NAME)
    """The library ID."""
    ref: str = Field(min_length=1, max_length=MAX_NAME)
    """The version."""


class EmbeddingPlanOut(Dto):
    """What an ``embed`` job of one version is to do: which space, which manifest, how much."""

    space_id: int | None
    """The space the version is embedded into; null when nothing is to be sent."""
    manifest_id: str | None
    """The version's active manifest; null when nothing is to be sent."""
    missing: int
    """Chunks of the manifest without a vector in the space when the plan was made, each once
    (a chunk held by several identical files is embedded once)."""
    created: bool
    """This plan created the space: the model changed, so every version needs embedding."""
    skipped: EmbeddingSkip | None
    """Why nothing is to be sent, if nothing is."""


class EmbedBatchCommand(Dto):
    """One batch of an ``embed`` job: the next chunks of the manifest without a vector."""

    library: str = Field(min_length=1, max_length=MAX_NAME)
    """The library ID (its AI setting is read again)."""
    ref: str = Field(min_length=1, max_length=MAX_NAME)
    """The version (its article titles are part of what is embedded)."""
    manifest_id: str = Field(min_length=1, max_length=MAX_NAME)
    """The manifest the plan named."""
    space_id: int
    """The space the plan named."""


class EmbeddedBatchOut(Dto):
    """What one batch embedded."""

    embedded: int
    """Vectors stored."""
    input_tokens: int
    """Tokens the provider reported."""
    left: int | None
    """Chunks of the manifest still without a vector after the batch, counted like the plan's
    ``missing``; fewer than the plan's ``missing`` less what was embedded when another job
    embedded chunks shared with it meanwhile. Null when the job stops without counting (the
    model changed, the library's AI was switched off, the space was retired)."""
    finished: bool
    """No chunk of the manifest is left to embed (or nothing may be sent any more)."""


class FinishEmbeddingCommand(Dto):
    """An ``embed`` job finished its version: switch spaces once one covers every version."""

    space_id: int
    """The space the job embedded into."""


class FinishedEmbeddingOut(Dto):
    """The space after the check, and the spaces it replaced."""

    space_id: int
    """The space."""
    state: SpaceState
    """`active` once it covers every version of every library with AI on."""
    retired: list[int]
    """The spaces retired now that it covers everything (their vectors are dropped)."""


class UnembeddedVersionsQuery(Dto):
    """Which versions the instance's embedding model has not fully embedded."""

    library: str | None = Field(default=None, max_length=MAX_NAME)
    """Only this library's; every library's when null."""


class VersionRefOut(Dto):
    """One version of one library."""

    library: str
    """The library ID."""
    ref: str
    """The version."""


class UnembeddedVersionsOut(Dto):
    """Versions to queue ``embed`` jobs for."""

    versions: list[VersionRefOut]
    """Versions with an active manifest, of libraries with AI on, not covered by the space of
    the configured model; empty when no embedding model is configured."""
