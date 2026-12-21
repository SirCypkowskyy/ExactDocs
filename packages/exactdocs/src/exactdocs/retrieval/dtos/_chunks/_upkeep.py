"""Discarding, collecting, removing and retagging stored chunk rows."""

from typing import Self

from pydantic import Field, model_validator

from exactdocs.retrieval.constants._queries import DEFAULT_GRACE_SECONDS, MAX_TAGS
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.models import Removed
from exactdocs_kernel import MAX_PATH


class DiscardPendingChunksCommand(Dto):
    """Discard the chunk rows of manifests the catalog still holds as pending.

    A manifest the catalog does not know is discarded only once it is older than a grace period,
    because indexing may legitimately run before the catalog has answered for it.

    At least one filter is required, like the catalog's command.
    """

    manifest_id: str | None = None
    """Only this manifest."""
    library: str | None = Field(default=None)
    """`/owner/repo`, any letter case."""
    older_than_seconds: int | None = Field(default=None, ge=0)
    """Only manifests indexed at least this many seconds ago."""

    @model_validator(mode="after")
    def _has_a_filter(self) -> Self:
        """Refuse a command without any filter.

        Returns:
            The command unchanged.

        Raises:
            ValueError: No filter is given.
        """
        if self.manifest_id is None and self.library is None and self.older_than_seconds is None:
            message = "give a manifest_id, a library or older_than_seconds"
            raise ValueError(message)
        return self


class CollectChunksCommand(Dto):
    """Collect chunk rows of manifests the catalog no longer knows, and unused chunk sets."""

    grace_seconds: int = Field(default=DEFAULT_GRACE_SECONDS, ge=0)
    """How long, in seconds, chunks of a replaced or removed version are kept before collection."""


class RemoveChunksCommand(Dto):
    """Delete the chunk rows of these manifests, which the catalog has just deleted."""

    manifest_ids: list[str] = Field(max_length=100_000)
    """The manifests the catalog deleted."""


class ArticleTagsIn(Dto):
    """The tags an article of a manifest carries now (every source, already normalized)."""

    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The article's path in the manifest."""
    tags: list[str] = Field(max_length=2 * MAX_TAGS)
    """Its tags now, normalized."""


class RetagArticlesCommand(Dto):
    """Copy the articles' current tags onto their chunk rows, without chunking anything again."""

    manifest_id: str = Field(min_length=1)
    """The manifest whose chunk rows are retagged."""
    articles: list[ArticleTagsIn] = Field(max_length=100_000)
    """Each article with its current tags."""


class RetaggedChunks(Dto):
    """How many chunk rows got other tags."""

    chunks: int
    """Chunk rows whose tags changed."""


class RemovedChunks(Dto):
    """What a discard or collection deleted."""

    manifests: int
    """Manifests whose chunk rows were deleted."""
    chunk_sets: int
    """Chunk sets deleted because no manifest used them any more."""

    @classmethod
    def from_model(cls, removed: Removed) -> Self:
        """Map the domain value object.

        Args:
            removed: What was deleted.

        Returns:
            The DTO.
        """
        return cls(manifests=removed.manifests, chunk_sets=removed.chunk_sets)
