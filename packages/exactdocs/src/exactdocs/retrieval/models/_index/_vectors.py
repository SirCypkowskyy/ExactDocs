"""Embedding spaces, vector coverage, pending chunks and embedding job inputs and results.

Space specifications and vector checks describe valid vectors. ``EmbeddingSkip`` explains why
a job sends nothing. ``EmbeddingSource`` and ``ManifestPaths`` describe chunk sources and article
paths. ``EmbeddedTexts`` records the returned vectors and their cost.
"""

import math
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import NewType

from exactdocs.retrieval.constants._indexes import (
    EMBEDDING_INPUT_FORMAT,
    MAX_EMBEDDING_DIMENSIONS,
    MAX_FLOAT32,
)
from exactdocs.retrieval.constants._queries import CHARS_PER_TOKEN
from exactdocs.retrieval.errors import (
    InvalidEmbeddingSpaceError,
    InvalidVectorError,
    VectorDimensionError,
)

EmbeddingSpaceId = NewType("EmbeddingSpaceId", int)


class VectorMetric(StrEnum):
    """How two vectors of a space are compared."""

    COSINE = "cosine"
    """Cosine distance: 1 minus the cosine of their angle (0 is the same direction)."""


class SpaceState(StrEnum):
    """Where an embedding space is in its life."""

    BUILDING = "building"
    """Created for a new model: versions are being embedded into it."""
    ACTIVE = "active"
    """The space hybrid searches use."""
    RETIRED = "retired"
    """Replaced by another space; its vectors are dropped and it takes no new ones."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingSpec:
    """What makes vectors comparable: one model, its dimensions and what was embedded.

    Two specs that differ in anything need two spaces: their vectors are never compared. The
    profile's base URL or key is not part of it, so moving a model to another endpoint keeps
    its space.
    """

    profile_kind: str
    """The provider profile's kind (``openai``, ``local``...)."""
    model: str
    """The embedding model's name, as the provider spells it."""
    dimensions: int
    """How many numbers each vector holds."""
    input_format: int = EMBEDDING_INPUT_FORMAT
    """What a chunk's embedding is computed from (``EMBEDDING_INPUT_FORMAT``)."""
    metric: VectorMetric = VectorMetric.COSINE
    """How vectors are compared."""

    def __post_init__(self) -> None:
        """Refuse a spec no store can hold.

        Raises:
            InvalidEmbeddingSpaceError: No model or kind, or dimensions out of range.
        """
        if not self.model.strip() or not self.profile_kind.strip():
            reason = "the profile kind and the model must not be blank"
            raise InvalidEmbeddingSpaceError(reason)
        if not 1 <= self.dimensions <= MAX_EMBEDDING_DIMENSIONS:
            reason = f"dimensions must be between 1 and {MAX_EMBEDDING_DIMENSIONS}"
            raise InvalidEmbeddingSpaceError(reason)


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingSpace:
    """A set of vectors made by one ``EmbeddingSpec``; vectors of two spaces never meet."""

    id: EmbeddingSpaceId
    """Given by the store when the space is created; never reused."""
    spec: EmbeddingSpec
    """The model and format every vector of the space was made with."""
    state: SpaceState
    """Building, active or retired."""
    created_at: datetime
    """When the space was created."""
    activated_at: datetime | None = None
    """When it became the active space, if it did."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VectorCoverage:
    """How much of one manifest a space has vectors for."""

    chunks: int
    """The manifest's chunks."""
    embedded: int
    """Of those, how many have a vector in the space."""

    @property
    def complete(self) -> bool:
        """Every chunk of the manifest has a vector (a manifest without chunks is complete).

        Returns:
            True when nothing is left to embed.
        """
        return self.embedded >= self.chunks


def checked_vector(values: Sequence[float], dimensions: int) -> tuple[float, ...]:
    """Return a vector that can be stored in, or searched in, a space of ``dimensions``.

    Args:
        values: The vector as a model returned it.
        dimensions: The space's dimensions.

    Returns:
        The values as floats.

    Raises:
        VectorDimensionError: The length is not the space's.
        InvalidVectorError: A value is not a finite float32, or every value is zero.
    """
    vector = tuple(float(v) for v in values)
    if len(vector) != dimensions:
        raise VectorDimensionError(dimensions, len(vector))
    if not all(math.isfinite(v) and abs(v) <= MAX_FLOAT32 for v in vector) or not any(vector):
        raise InvalidVectorError
    return vector


def as_float32(vector: Sequence[float]) -> tuple[float, ...]:
    """Round a checked vector to 32-bit floats, as every vector store keeps it.

    An external copy written from these values equals what the database stores, so a rebuild
    from the database finds the same distances.

    Args:
        vector: The values (finite, within float32's range).

    Returns:
        The values a store reads back.
    """
    return struct.unpack(f"<{len(vector)}f", struct.pack(f"<{len(vector)}f", *vector))


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingArticle:
    """How many of the pending chunks are embedded with one article's title."""

    manifest_id: str
    """The manifest the chunks are counted under (the first one holding each chunk)."""
    article_path: str
    """The article (the first path holding each chunk)."""
    chunks: int
    """The chunks."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingChunks:
    """Stored chunks some manifests hold that have no vector yet, each counted once."""

    chunks: int
    """Distinct stored chunks."""
    characters: int
    """Characters of their text and heading paths (titles are added by ``with_titles``)."""
    articles: tuple[PendingArticle, ...] = ()
    """Where the chunks are, per article: their titles are embedded with them."""

    def with_titles(self, titles: Mapping[tuple[str, str], str]) -> PendingChunks:
        """Count each chunk's article title in, as it is embedded (input format 1).

        Args:
            titles: The title of each (manifest ID, article path).

        Returns:
            The same chunks with their titles' characters added.
        """
        extra = sum(
            len(titles.get((a.manifest_id, a.article_path), "")) * a.chunks for a in self.articles
        )
        return replace(self, characters=self.characters + extra)

    @property
    def estimated_tokens(self) -> int:
        """Estimate their tokens at ``CHARS_PER_TOKEN`` characters each, never by a tokenizer.

        Returns:
            The estimate, rounded up.
        """
        return -(-self.characters // CHARS_PER_TOKEN)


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
