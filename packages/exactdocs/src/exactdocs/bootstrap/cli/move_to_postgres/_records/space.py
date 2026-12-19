"""A live embedding space and its expected vector count."""

from dataclasses import dataclass

from exactdocs.retrieval.models import EmbeddingSpaceId


@dataclass(frozen=True, slots=True, kw_only=True)
class Space:
    """A live embedding space of the SQLite database and its vectors."""

    id: EmbeddingSpaceId
    """The space."""
    dimensions: int
    """Its vectors' dimensions."""
    vectors: int
    """How many it holds."""
