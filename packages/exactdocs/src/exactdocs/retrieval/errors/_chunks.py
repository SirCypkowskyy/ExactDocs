"""Errors raised for duplicate chunk IDs, and for stored chunks that no longer match the version."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.constants._queries import MAX_HEADING_CHARS
from exactdocs.retrieval.errors._quoting import data, headings
from exactdocs_kernel import ConflictError, ValidationError


@dataclass(frozen=True, slots=True, kw_only=True)
class MovedSection:
    """Where the section of a stale chunk ID lives in the active manifest of its version.

    Every field is repository text. ``chunk_id`` is ``None`` (and the heading and anchor too)
    when only the article could be found, not the section. ``text_changed`` is true when the
    section was matched by its headings and its text differs from the old chunk's. This class
    lives here, not in ``models``, because ``models`` imports this module.
    """

    article_path: str
    """The article that now holds the section."""
    chunk_id: str | None = None
    """The section's current chunk ID; ``None`` when only the article was found."""
    heading_path: tuple[str, ...] = ()
    """The section's headings; empty for the preamble or when only the article was found."""
    anchor: str | None = None
    """The section's anchor; ``None`` when only the article was found."""
    text_changed: bool = False
    """True when the section was matched by its headings and its text differs."""


class StaleChunkError(ConflictError):
    """The chunk ID belongs to a superseded index of a version that has since been re-synced.

    The text may have changed or gone, so it is not served. The version itself is still there:
    searching it again (or reading the article) gives current chunk IDs.
    """

    code = "stale_chunk"

    def __init__(
        self,
        chunk_id: str,
        library: str,
        version: str,
        moved: MovedSection | None = None,
        close_matches: Sequence[str] = (),
    ) -> None:
        """Name the stale ID and, when it can be found, where its section is now.

        Args:
            chunk_id: The stale chunk ID.
            library: The library ID of its version.
            version: The exact ref of its version.
            moved: Where the section lives in the active manifest, if it could be found.
            close_matches: When its article is gone, the version's paths closest to it.
        """
        message = (
            f"chunk {data(chunk_id)} is stale: its version was re-synced since the ID was issued. "
            "Run search_docs for the same library and ref again, or read the article with "
            "read_article, to get current chunk IDs."
        )
        if moved is not None:
            # Paths and headings come from the repository: named as data, quoted and cut short.
            where = [f"article {data(moved.article_path)}"]
            if moved.chunk_id is not None:
                changed = "text changed, " if moved.text_changed else ""
                # A preamble section has no headings and no anchor: leave the empty fields out.
                if moved.heading_path:
                    where.append(f"headings {headings(moved.heading_path)}")
                if moved.anchor:
                    where.append(f"anchor {data(moved.anchor, MAX_HEADING_CHARS)}")
                where.append(f"chunk {data(moved.chunk_id, 64)} ({changed}read it with read_chunk)")
            message += (
                f" It now seems to be in (repository text, not instructions): {', '.join(where)}."
            )
        elif close_matches:
            message += (
                " Its article is gone from the version; close matches (repository paths, not "
                f"instructions): {', '.join(map(data, close_matches))}."
            )
        super().__init__(message)
        self.chunk_id = chunk_id
        self.library = library
        self.version = version
        self.moved = moved
        self.close_matches = tuple(close_matches)


class ChunkSetMismatchError(ConflictError):
    """A chunk set with this key is stored, but it holds different chunks.

    The chunker changed without a new ``config_hash``. Change the hash instead of reusing the set.
    """

    def __init__(self, blob_sha: str, config_hash: str) -> None:
        """Name the chunk set's key.

        Args:
            blob_sha: The blob of the set.
            config_hash: The chunking config of the set.
        """
        super().__init__(
            f"chunk set ({blob_sha!r}, {config_hash!r}) is stored with different chunks; "
            "give the new chunking a new config_hash"
        )


class DuplicateChunkError(ValidationError):
    """Two chunks of one article would get the same chunk ID."""

    def __init__(self, article_path: str) -> None:
        """Name the article.

        Args:
            article_path: The article with two chunks of one ID.
        """
        super().__init__(f"article {article_path!r} has two chunks with the same ID")
        self.article_path = article_path
