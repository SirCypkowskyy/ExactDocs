"""Indexing a manifest's chunks, and reading stored chunk sets back."""

from typing import Self

from pydantic import Field, model_validator

from exactdocs.retrieval.dtos._base import Dto


class ChunkHeadingIn(Dto):
    """One heading a chunk holds."""

    heading_path: list[str] = Field(min_length=1)
    """The heading and every heading above it."""
    anchor: str
    """The heading's own anchor in the article."""
    starts_chunk: bool
    """True for the heading the chunk is named after; false for one merged into it."""


class ChunkHeadingOut(Dto):
    """One heading a stored chunk holds."""

    heading_path: list[str]
    """The heading and every heading above it."""
    anchor: str
    """The heading's own anchor in the article."""
    starts_chunk: bool
    """True for the heading the chunk is named after; false for one merged into it."""


class ChunkIn(Dto):
    """One chunk as the chunker produced it."""

    heading_path: list[str]
    """The chunk's heading and every heading above it; empty for the text before the first one."""
    occurrence_index: int = Field(ge=0)
    """Among the article's sections with the same heading path: 0, 1, ... in reading order; every
    part of a split section has its section's."""
    part: int = Field(default=0, ge=0)
    """Among the parts of a section split at its blocks: 0, 1, ...; 0 for a section not split."""
    content: str
    """The chunk's text, verbatim."""
    content_hash: str = Field(min_length=1)
    """Hash of `content`, to tell chunks apart without their text."""
    anchor: str
    """Anchor of the chunk's heading in the article; empty when it has none."""
    code_languages: list[str] = Field(default_factory=list)
    """Languages of the chunk's fenced code blocks."""
    headings: list[ChunkHeadingIn] | None = None
    """Every heading the chunk holds, in order, the one it is named after first; null: not
    recorded (a chunk set stored before heading records existed). A part after the first (`part`
    above 0) holds no heading of its own, so none of its records starts it."""

    @model_validator(mode="after")
    def _headings_match_the_chunk(self) -> Self:
        """Refuse heading records that contradict the chunk's own heading.

        Returns:
            The chunk unchanged.

        Raises:
            ValueError: A first part (`part` 0) with a heading does not have its own heading as
                its first record and only starting one, or another chunk has a starting record.
        """
        if self.headings is None:
            return self
        starting = [(h.heading_path, h.anchor) for h in self.headings if h.starts_chunk]
        own = [(self.heading_path, self.anchor)] if self.heading_path and not self.part else []
        if starting != own or (starting and not self.headings[0].starts_chunk):
            message = "the first heading record, and only it, is the chunk's own heading"
            if self.part:
                message = "a part after the first of a section holds no heading of its own"
            raise ValueError(message)
        return self


class ArticleChunksIn(Dto):
    """The chunks of one article of the manifest, in reading order."""

    path: str = Field(min_length=1)
    """The article's path in the repository."""
    blob_sha: str = Field(min_length=1)
    """Git blob SHA of the article."""
    tags: list[str] = Field(default_factory=list)
    """Copied onto every chunk row."""
    chunks: list[ChunkIn]
    """The article's chunks, in reading order."""


class IndexManifestCommand(Dto):
    """Index the chunks of a catalog manifest; invisible until the catalog activates it."""

    manifest_id: str = Field(min_length=1)
    """The catalog's manifest ID."""
    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The ref the manifest was imported from."""
    config_hash: str = Field(min_length=1)
    """Chunking-config hash the chunks were made with."""
    articles: list[ArticleChunksIn]
    """Every article of the manifest, with its chunks."""


class IndexedManifestOut(Dto):
    """The chunk IDs of every article, and how many chunk sets were new."""

    manifest_id: str
    """The manifest indexed."""
    chunk_ids: dict[str, list[str]]
    """Chunk IDs by article path, in order."""
    chunk_sets_stored: int
    """Chunk sets that were not stored yet."""
    already_indexed: bool = Field(default=False)
    """True when this manifest ID was indexed before; nothing changed."""


class GetChunkSetsQuery(Dto):
    """The chunk sets of these blobs under this chunking config."""

    config_hash: str = Field(min_length=1)
    """Chunking-config hash the chunk sets were made with."""
    blob_shas: list[str] = Field(max_length=5000)
    """Git blob SHAs of the articles whose chunk sets are wanted."""


class SetChunkOut(Dto):
    """One stored chunk of a chunk set."""

    heading_path: list[str]
    """The chunk's heading and every heading above it; empty for the text before the first one."""
    occurrence_index: int
    """Among the article's sections with the same heading path: 0, 1, ... in reading order."""
    part: int = 0
    """Among the parts of a section split at its blocks: 0, 1, ...; 0 for a section not split."""
    content: str
    """The chunk's text, verbatim."""
    content_hash: str
    """Hash of `content`."""
    anchor: str
    """Anchor of the chunk's heading in the article; empty when it has none."""
    code_languages: list[str]
    """Languages of the chunk's fenced code blocks."""
    headings: list[ChunkHeadingOut] | None = None
    """Every heading the chunk holds, in order; null when they were not recorded."""


class ChunkSetsOut(Dto):
    """The chunks of every requested blob that is stored, in reading order, by blob SHA."""

    chunks: dict[str, list[SetChunkOut]]
    """Each stored blob's chunks, in reading order, by blob SHA; a blob not stored is left out."""
