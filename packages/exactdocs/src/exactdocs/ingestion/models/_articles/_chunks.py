"""The chunks an import cuts an article into, each with its heading path."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ChunkHeading:
    """One heading a chunk holds, as the chunker found it."""

    heading_path: tuple[str, ...]
    """The heading and every heading above it, whatever the split level."""
    anchor: str
    """The heading's own GitHub-style anchor in the article."""
    starts_chunk: bool
    """True for the heading the chunk starts with (and is named after); false for one merged in."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleChunk:
    """One section of an article. The contents of all chunks, joined, are the article body."""

    heading_path: tuple[str, ...]
    """Empty for the text before the first heading."""
    occurrence_index: int
    """Among sections with the same heading path: 0, 1, ...; every part of a split section has
    its section's."""
    part: int = 0
    """Among the parts of a section split at its blocks (#141): 0, 1, ...; 0 for a section that
    is not split."""
    position: int
    """0-based index in the article."""
    content: str
    """The chunk's Markdown, verbatim."""
    content_hash: str
    """SHA-256 of ``content``, hexadecimal."""
    anchor: str
    """GitHub-style, unique in the article; empty before the first heading."""
    code_languages: tuple[str, ...] = ()
    """Languages of the fenced code blocks in it, in order of first appearance."""
    headings: tuple[ChunkHeading, ...] | None = None
    """Every heading the chunk holds, in order; ``None`` when not recorded (a chunk set stored
    before heading records existed)."""
