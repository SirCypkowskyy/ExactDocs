"""What embedding would cost, how far each space has got, and chunk counts per version."""

from datetime import datetime

from pydantic import Field

from exactdocs.retrieval.constants._queries import ESTIMATED_TOKENS_DESCRIPTION
from exactdocs.retrieval.constants._spending import ESTIMATE_NOTE
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.models import SpaceState


class EmbeddingEstimateOut(Dto):
    """What embedding every version not embedded yet would send and cost, before it runs.

    Counted from characters, never with the model's tokenizer, and priced with the bundled price
    list: an estimate, as `note` says.
    """

    model: str | None
    """The embedding role's model, `<profile>:<model>`; null when none is configured."""
    space_id: int | None
    """The space of that model, if it has one yet."""
    versions: int
    """Versions looked at: active ones of libraries with AI on."""
    chunks: int
    """Distinct stored chunks without a vector (a blob shared by versions counts once)."""
    characters: int
    """Characters of their text, heading paths and article titles, as they are embedded."""
    estimated_tokens: int = Field(description=ESTIMATED_TOKENS_DESCRIPTION)
    """Tokens estimated from `characters`; its schema description is
    ``ESTIMATED_TOKENS_DESCRIPTION``."""
    usd_per_million_tokens: float | None
    """The model's input price; null when the price list does not know the model."""
    estimated_usd: float | None
    """The estimated tokens at that price; null without a price."""
    note: str = Field(default=ESTIMATE_NOTE)
    """How the numbers were made."""


class EmbeddingSpaceProgressOut(Dto):
    """How far one embedding space has got: the versions and chunks it has vectors for."""

    id: int
    """The space's ID."""
    profile_kind: str
    """The kind of profile its model was called through (`openai-compatible`, `local`...)."""
    model: str
    """The model, as its provider names it."""
    dimensions: int
    """Numbers per vector."""
    state: SpaceState
    """`building` while its first run is under way, `active` once it is searched."""
    current: bool
    """It is the configured embedding model's space; an older one is retired once it is done."""
    created_at: datetime
    """When it was created."""
    activated_at: datetime | None
    """When it became the searched space; null while building."""
    versions: int
    """Active versions of libraries with AI on."""
    versions_embedded: int
    """Of those, the versions it has a vector for every chunk of."""
    chunks: int
    """Chunks of those versions."""
    chunks_embedded: int
    """Of those, the chunks it has a vector for."""


class EmbeddingProgressOut(Dto):
    """The configured embedding model and how far each embedding space has got (RET-01)."""

    model: str | None
    """The configured embedding model, `<profile>:<model>`; null when none is."""
    spaces: list[EmbeddingSpaceProgressOut]
    """Every space that is not retired, oldest first; none without a vector store."""


class CountVersionChunksQuery(Dto):
    """Count the chunks of some versions of one library, and those embedded (#513)."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    refs: list[str]
    """The exact refs; a ref with no indexed active manifest counts 0."""


class VersionChunksOut(Dto):
    """How many chunks one version has in the search index, and how many are embedded."""

    chunks: int
    """The chunk rows of its active manifest (one per article path holding the chunk)."""
    embedded_chunks: int
    """Of those, the ones with a vector in the configured embedding model's space; 0 while no
    model or no vector store is configured, or the space does not exist yet."""


class VersionChunkCounts(Dto):
    """The chunk counts of the versions asked for."""

    versions: dict[str, VersionChunksOut]
    """By ref; every ref asked for is present (0 and 0 for one that is not indexed)."""
