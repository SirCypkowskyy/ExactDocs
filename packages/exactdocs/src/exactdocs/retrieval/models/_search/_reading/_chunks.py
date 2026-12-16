"""The exact version a search is pinned to, and its chunks as a manifest holds them."""

from dataclasses import dataclass

from exactdocs.retrieval.models._index import Chunk, ChunkId, ChunkSetKey


@dataclass(frozen=True, slots=True, kw_only=True)
class DocTarget:
    """The exact library version a search is pinned to. Version is a hard filter."""

    library: str
    """The library ID, `/owner/repo`."""
    version: str
    """The exact ref."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestChunk:
    """A chunk as one manifest sees it: its ID, its place in the article and the article's tags."""

    chunk_id: ChunkId
    """The chunk's ID in this version (``chunk_id``)."""
    article_path: str
    """The article's path in the version."""
    position: int
    """0-based index in the article."""
    total: int
    """Number of chunks of the article."""
    prev_chunk_id: ChunkId | None
    """The chunk before it in the article; ``None`` for the first."""
    next_chunk_id: ChunkId | None
    """The chunk after it in the article; ``None`` for the last."""
    tags: tuple[str, ...]
    """The article's tags, copied onto the row so a search can filter on them."""
    chunk_set: ChunkSetKey
    """The chunk set holding the text; ``position`` is its index there."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredChunk:
    """A chunk with its content, as ``read_chunk`` returns it."""

    manifest_id: str
    """The manifest the row belongs to."""
    version_id: str
    """`<library>/<ref>` the manifest was indexed under."""
    row: ManifestChunk
    """The chunk as the manifest sees it."""
    chunk: Chunk
    """The chunk's content."""
