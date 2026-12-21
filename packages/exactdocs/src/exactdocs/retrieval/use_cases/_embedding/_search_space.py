"""Whether a version can be searched with vectors now, and in which space."""

from dataclasses import dataclass

from exactdocs.retrieval.models import EmbeddingSpace


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchSpace:
    """Whether a version can be searched with vectors now, and in which space."""

    searchable: bool
    """False while the configured model has not embedded the whole version."""
    space: EmbeddingSpace | None
    """The configured model's space, which covers the version; ``None`` without a model."""
