"""Chunks: the sections an article is cut into and the keys they are stored under."""

import hashlib
import json
from dataclasses import dataclass
from typing import NewType

ChunkId = NewType("ChunkId", str)


type ChunkSetKey = tuple[str, str]  # (git blob SHA, chunking-config hash)


type ChunkKey = tuple[str, str, int]
"""One stored chunk: (git blob SHA, chunking-config hash, position in its chunk set).

Shared by every manifest that holds the blob with the same chunking, so a vector keyed by it is
computed once for all of them.
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class ChunkHeading:
    """One heading a chunk holds: a chunking config may merge several headings into one chunk."""

    heading_path: tuple[str, ...]
    """The heading and every heading above it."""
    anchor: str
    """The heading's own anchor in the article."""
    starts_chunk: bool
    """True for the heading the chunk is named after; false for one merged into it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Chunk:
    """One section of an article, as the chunker cut it."""

    heading_path: tuple[str, ...]
    """The chunk's heading and every heading above it; empty for the preamble."""
    occurrence_index: int
    """Among sections with the same heading path: 0, 1, ... in reading order; every part of a
    split section has its section's, so ``(heading_path, occurrence_index)`` names a section."""
    content: str
    """The chunk's text, verbatim."""
    content_hash: str
    """Hash of ``content``; part of the chunk's ID."""
    anchor: str
    """Anchor of the chunk's heading in the article; empty when it has none."""
    code_languages: tuple[str, ...] = ()
    """Languages of the chunk's fenced code blocks."""
    headings: tuple[ChunkHeading, ...] | None = None
    """Every heading the chunk holds, in order; ``None`` for a chunk stored before they were
    recorded. Not part of ``ChunkSet.digest``: they follow from the text and the config hash."""
    part: int = 0
    """Among the parts of a section split at its blocks (#141): 0, 1, ...; 0 for a section not
    split. Part of the chunk's ID when above 0."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ChunkSet:
    """The ordered chunks of one blob under one chunking config; shared by every version."""

    blob_sha: str
    """The git blob SHA of the article."""
    config_hash: str
    """Hash of the chunking config the set was cut with."""
    chunks: tuple[Chunk, ...]
    """The chunks, in reading order."""

    @property
    def key(self) -> ChunkSetKey:
        """Where the set is stored."""
        return (self.blob_sha, self.config_hash)

    @property
    def digest(self) -> str:
        """Fingerprint of the chunks, to notice a set stored under the same key but cut differently.

        A key is (blob, ``config_hash``); the caller must change ``config_hash`` whenever the
        chunker changes. The repository compares digests so a forgotten bump fails loudly.
        """
        parts = [
            # ``part`` only when above 0: a set stored before parts existed keeps its digest
            [list(c.heading_path), c.occurrence_index, c.content_hash, c.anchor]
            + ([c.part] if c.part else [])
            for c in self.chunks
        ]
        return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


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
