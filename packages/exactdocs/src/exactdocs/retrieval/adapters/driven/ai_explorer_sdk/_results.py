"""What the read tools return: the types the sandbox sees."""

from typing import TypedDict


class ArticleItem(TypedDict):
    """An article of the version."""

    path: str
    """Its path, the argument of ``article_outline`` and ``read_article``."""
    title: str
    """Its title."""


class OutlineHeading(TypedDict):
    """One heading of an article's outline."""

    heading_path: list[str]
    """The heading and its parents, outermost first."""
    chunk_id: str | None
    """The chunk holding the heading, for ``read_chunk``; null when none records it."""


class ArticleOutlineResult(TypedDict):
    """An article's headings in document order (no body text)."""

    path: str
    """The article."""
    found: bool
    """False when the version has no article at this path."""
    headings: list[OutlineHeading]
    """Every heading, in document order."""


class ArticleRead(TypedDict):
    """An article's Markdown."""

    path: str
    """The article."""
    found: bool
    """False when the version has no article at this path."""
    content: str
    """Its text, verbatim; empty when not found."""
    truncated: bool
    """True when the text was cut."""


class ChunkRead(TypedDict):
    """One chunk (a section) of the version."""

    chunk_id: str
    """Its ID."""
    found: bool
    """False when the version has no such chunk."""
    article_path: str
    """The article it belongs to; empty when not found."""
    heading_path: list[str]
    """Its headings, outermost first."""
    content: str
    """Its text, verbatim; empty when not found."""
    prev_chunk_id: str | None
    """The chunk before it in the article."""
    next_chunk_id: str | None
    """The chunk after it in the article."""


class SearchHitItem(TypedDict):
    """One BM25 hit of ``search_docs``."""

    chunk_id: str
    """The chunk's ID, for ``read_chunk`` and the answer."""
    article_path: str
    """Its article."""
    heading_path: list[str]
    """Its headings, outermost first."""
    snippet: str
    """The matching part of its text."""
