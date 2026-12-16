"""What an ``embed`` job of a version reads and what the model gives back."""

from dataclasses import dataclass
from enum import StrEnum


class EmbeddingSkip(StrEnum):
    """Why an ``embed`` job of a version sends nothing."""

    NO_MODEL = "no_embedding_model"
    """No embedding model is configured (or its profile does not exist)."""
    AI_OFF = "ai_off"
    """The library has AI off: nothing of it is ever sent to a provider."""
    NO_VERSION = "no_version"
    """The version has no active manifest (it was removed meanwhile)."""
    VECTOR_STORE_UNAVAILABLE = "vector_store_unavailable"
    """No vector store, or it cannot be loaded (sqlite-vec, pgvector): nothing could be stored."""
    SPACE_CHANGED = "space_changed"
    """The embedding model changed meanwhile: the job of the new model embeds the version."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingSource:
    """What one stored chunk is embedded from, as a manifest holds it."""

    article_path: str
    """Where the chunk's article is in the manifest (its title comes from the catalog)."""
    heading_path: tuple[str, ...]
    """The chunk's heading and every heading above it."""
    content: str
    """The chunk's text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddedTexts:
    """Vectors a model returned, in the order of the texts, and what it said they cost."""

    vectors: tuple[tuple[float, ...], ...]
    """One vector per text."""
    input_tokens: int
    """Tokens the provider reported in its returned ``usage``; 0 when it reported none."""
    requests: int
    """Calls made to the provider."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestPaths:
    """Some articles of one manifest, by path: whose titles are embedded with their chunks."""

    manifest_id: str
    """The manifest."""
    paths: tuple[str, ...]
    """The article paths."""
