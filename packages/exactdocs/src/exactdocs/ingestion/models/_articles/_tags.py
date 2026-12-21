"""Tag rules, and the tags an article takes from its front matter and its path."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import starmap
from typing import Self

from exactdocs.ingestion.constants._models import MAX_TAG_RULES
from exactdocs.ingestion.errors import (
    InvalidTagError,
    TagProblem,
)
from exactdocs.ingestion.models._sources._selection import PathSelection
from exactdocs_kernel import MAX_TAGS, normalize_tag


@dataclass(frozen=True, slots=True, kw_only=True)
class TagRule:
    """Articles whose path matches the glob get the tag (``docs/api/** -> api``).

    The glob follows the rules of ``PathSelection`` (and so only ``.md``/``.mdx`` files match).
    """

    selection: PathSelection
    """The glob, as a selection of one include pattern."""
    tag: str
    """The tag, normalized."""

    @classmethod
    def of(cls, pattern: str, tag: str) -> Self:
        """Validate the glob and normalize the tag; a tag that cannot be one is refused.

        Args:
            pattern: A path pattern.
            tag: The tag as given.

        Returns:
            The rule.

        Raises:
            InvalidTagError: The tag cannot be one.
        """
        if (normalized := normalize_tag(tag)) is None:
            raise InvalidTagError(TagProblem.INVALID)
        return cls(selection=PathSelection.of([pattern]), tag=normalized)

    @classmethod
    def many(cls, pairs: Sequence[tuple[str, str]]) -> tuple[Self, ...]:
        """Build the rules of a library: bounded and duplicate-free.

        Args:
            pairs: ``(pattern, tag)`` of each rule.

        Returns:
            The rules, in order, without duplicates.

        Raises:
            InvalidTagError: There are too many rules.
        """
        if len(pairs) > MAX_TAG_RULES:
            raise InvalidTagError(TagProblem.TOO_MANY)
        return tuple(dict.fromkeys(starmap(cls.of, pairs)))

    @property
    def pattern(self) -> str:
        """The glob, as cleaned."""
        return self.selection.include[0]


def article_tags(path: str, declared: Sequence[str], rules: Sequence[TagRule]) -> tuple[str, ...]:
    """Combine the tags of the rules matching ``path`` with the front-matter ones.

    Rule tags come first (they are the library owner's), then ``declared`` (already normalized by
    ``parse_article``); duplicates go; at most ``MAX_TAGS`` are kept.

    Args:
        path: The article's repository path.
        declared: Its front-matter tags.
        rules: The library's tag rules.

    Returns:
        The article's imported tags.
    """
    return imported_tags(path, declared, rules).tags


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedTags:
    """An article's imported tags, and which of them come from the front matter and path rules.

    A tag both give is in both. The catalog keeps the sources so readers can tell them apart.
    """

    tags: tuple[str, ...]
    """Every imported tag: path rules first, then front matter, at most ``MAX_TAGS``."""
    front_matter: tuple[str, ...] = ()
    """Declared in the front matter, normalized."""
    rules: tuple[str, ...] = ()
    """Given by the library's tag rules that match the article's path."""


def imported_tags(path: str, declared: Sequence[str], rules: Sequence[TagRule]) -> ImportedTags:
    """Combine the tags of the rules matching ``path`` with the front-matter ones, keeping both.

    See ``article_tags`` for how they combine.

    Args:
        path: The article's repository path.
        declared: Its front-matter tags.
        rules: The library's tag rules.

    Returns:
        The article's imported tags and their sources.
    """
    ruled = tuple(dict.fromkeys(rule.tag for rule in rules if rule.selection.selects(path)))
    front_matter = tuple(dict.fromkeys(declared))
    return ImportedTags(
        tags=tuple(dict.fromkeys((*ruled, *front_matter)))[:MAX_TAGS],
        front_matter=front_matter,
        rules=ruled,
    )
