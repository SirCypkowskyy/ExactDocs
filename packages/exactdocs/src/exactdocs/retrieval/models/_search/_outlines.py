"""An article's heading tree, made from its chunks' heading paths."""

from dataclasses import dataclass

from exactdocs.retrieval.models._index import ChunkHeading, ChunkId


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionRef:
    """A chunk of an article without its text: enough to tell sections apart."""

    chunk_id: ChunkId
    """The chunk's ID."""
    position: int
    """0-based index in the article."""
    heading_path: tuple[str, ...]
    """The chunk's heading and every heading above it."""
    occurrence_index: int
    """Among sections with the same heading path: 0, 1, ... in reading order."""
    content_hash: str
    """Hash of the chunk's text."""
    anchor: str
    """Anchor of the chunk's heading in the article."""
    headings: tuple[ChunkHeading, ...] | None = None
    """Every heading the chunk holds, in order; ``None`` when they were not recorded."""
    part: int = 0
    """Among the parts of its section: 0, 1, ...; 0 for a section not split."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OutlineEntry:
    """Where one heading of an outline is: the chunk that holds it and its own anchor."""

    chunk_id: ChunkId
    """The chunk that starts with this heading, or that it was merged into."""
    anchor: str
    """The heading's own anchor in the article."""
    starts_chunk: bool
    """False when the chunking merged this heading into a chunk another heading starts."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OutlineNode:
    """One heading of an article's outline and the headings under it, in document order."""

    heading: str
    """The heading's text, untrusted repository text."""
    entry: OutlineEntry | None
    """The chunk that holds this heading; ``None`` when no chunk records it (a chunk stored
    before heading records existed, whose first heading is a deeper one)."""
    children: tuple[OutlineNode, ...]
    """The headings directly under it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Outline:
    """The heading tree of one article, made from its chunks' heading paths (no text)."""

    preamble: SectionRef | None
    """The chunk before the first heading, when the article has one."""
    sections: tuple[OutlineNode, ...]
    """The top-level headings."""
