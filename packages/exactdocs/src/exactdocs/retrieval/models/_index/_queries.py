"""What a full-text search asks an index: the text, its terms and a tag filter."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True, kw_only=True)
class TextQuery:
    """A full-text query as an external backend gets it: the text and the terms it matches by.

    ``terms`` are ``search_terms(text)``: the words whole and by their identifier parts, lower
    case. A backend matches any of them (they are alternatives) and never parses ``text`` as
    syntax. ``search`` and ``count`` never get a query without terms; ``hybrid`` may (only its
    vector counts then).
    """

    text: str
    """The query as the caller typed it."""
    terms: tuple[str, ...]
    """The distinct terms it is matched by, in order; never empty."""


class TagMatch(StrEnum):
    """How a tag filter combines its tags."""

    __module__ = "exactdocs.retrieval.models"  # the OpenAPI key names it, as catalog's TagMatch
    ANY = "any"
    ALL = "all"


@dataclass(frozen=True, slots=True, kw_only=True)
class TagFilter:
    """Which chunks may be ranked: those whose article has any / all of ``tags``.

    No tags keeps everything. The filter is applied before ranking, so the top ``limit`` are
    the best of the matching chunks, not the matching part of the best chunks.
    """

    tags: tuple[str, ...] = ()
    """The tags, normalized; none keeps every chunk."""
    match: TagMatch = TagMatch.ANY
    """Whether a chunk's article needs any or all of them."""

    def keeps(self, chunk_tags: Collection[str]) -> bool:
        """Tell whether a chunk with these tags passes.

        Args:
            chunk_tags: The tags of the chunk's article.

        Returns:
            True when the chunk may be ranked.
        """
        wanted = set(self.tags)
        if self.match is TagMatch.ALL:
            return wanted <= set(chunk_tags)
        return not wanted or bool(wanted & set(chunk_tags))
