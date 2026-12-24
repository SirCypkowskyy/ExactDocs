"""The tags of articles: imported and manual ones, where they come from, and a tag filter."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Self

from exactdocs.catalog.errors import InvalidManualTagsError, InvalidTagFilterError
from exactdocs.catalog.models._paths import check_path
from exactdocs_kernel import MAX_TAGS, normalize_tag


class TagMatch(StrEnum):
    """Whether an article needs any or all of the filter's tags."""

    __module__ = "exactdocs.catalog.models"  # the OpenAPI key names it
    ANY = "any"
    ALL = "all"


@dataclass(frozen=True, slots=True, kw_only=True)
class TagSelection:
    """Which articles a tag filter keeps. No tags keeps every article."""

    tags: frozenset[str] = frozenset()
    """The normalized tags; empty keeps every article."""
    match: TagMatch = TagMatch.ANY
    """Whether an article needs any or all of ``tags``."""

    @classmethod
    def of(cls, tags: Iterable[str], match: TagMatch = TagMatch.ANY) -> Self:
        """Normalize what a caller typed; refuse a value that is no tag, or too many.

        Args:
            tags: The tags as typed.
            match: Whether an article needs any or all of them.

        Returns:
            The selection.

        Raises:
            InvalidTagFilterError: A value is not a valid tag, or there are more than ``MAX_TAGS``.
        """
        raw = list(tags)
        found = [normalize_tag(tag) for tag in raw] if len(raw) <= MAX_TAGS else [None]
        if None in found:
            message = f"tags must be valid tags, at most {MAX_TAGS} of them"
            raise InvalidTagFilterError(message)
        return cls(tags=frozenset(t for t in found if t), match=match)

    def keeps(self, article_tags: Iterable[str]) -> bool:
        """Tell whether an article with these tags passes.

        Args:
            article_tags: The article's tags.

        Returns:
            True when the selection is empty or the article has any (or all) of its tags.
        """
        if not self.tags:
            return True
        have = self.tags & set(article_tags)
        return have == self.tags if self.match is TagMatch.ALL else bool(have)


class TagOrigin(StrEnum):
    """Where a tag of an article comes from; a tag may come from several places at once."""

    FRONT_MATTER = "front_matter"
    """Declared in the article's front matter."""
    PATH_RULE = "path_rule"
    """Given by one of the library's tag rules, whose pattern matches the article's path."""
    IMPORTED = "imported"
    """Imported, from the front matter or a path rule; which one was not recorded (a manifest
    stored before the origins were). A re-import or a change of the tag rules records it."""
    MANUAL = "manual"
    """Set by hand on the article's path, or on one it was renamed from."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TagSources:
    """The imported tags of an article, by source: what an import combined into its tags."""

    front_matter: tuple[str, ...] = ()
    """Declared in the front matter, normalized."""
    rules: tuple[str, ...] = ()
    """Given by the library's tag rules that match the article's path."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedTags:
    """An article's imported tags, and where they come from when that is known."""

    tags: tuple[str, ...]
    """Every imported tag, as the import combined and capped them."""
    sources: TagSources | None = None
    """Where they come from; ``None`` when it was not recorded."""


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class ManualTag:
    """A tag an entry carries because a user set it by hand on ``path``.

    ``path`` is the entry's own path, or an older path it was renamed from: the tag is changed or
    removed there (``ManualTags`` is keyed by the path that was tagged, not by its successors).
    """

    tag: str
    """The tag."""
    path: str
    """The path it was set on: the entry's own, or one it was renamed from."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ManualTags:
    """Tags a user set by hand on an article path of a library: they hold for every version.

    Keyed by path, not by version. A version whose import saw ``old`` renamed to ``new`` gives
    ``new`` the manual tags of ``old`` too (``ManualTags.reaching``), and so on back through the
    versions each rename map names, so a tag follows the article forward across moves.
    """

    path: str
    """The article path tagged."""
    tags: tuple[str, ...]
    """The tags, normalized and sorted."""

    @classmethod
    def of(cls, path: str, tags: Iterable[str]) -> Self:
        """Normalize what a user typed (sorted, no duplicates); refuse a value that is no tag.

        Args:
            path: The article path.
            tags: The tags as typed.

        Returns:
            The path's manual tags.

        Raises:
            InvalidManualTagsError: A value is not a valid tag, or there are more than
                ``MAX_TAGS``.
        """
        check_path(path)
        raw = list(tags)
        found = [normalize_tag(tag) for tag in raw]
        if len(raw) > MAX_TAGS or None in found:
            raise InvalidManualTagsError
        return cls(path=path, tags=tuple(sorted({t for t in found if t})))

    @staticmethod
    def reaching(
        origins: Mapping[str, Iterable[str]], by_path: Mapping[str, tuple[str, ...]]
    ) -> dict[str, tuple[ManualTag, ...]]:
        """Merge the manual tags each article gets: its own and those of the paths it came from.

        ``origins`` maps an article path to the older paths it was renamed from (any number of
        versions back); paths it leaves out only have their own tags. Each tag names the path it
        was set on, so a tag set on two of them is there twice.

        Args:
            origins: Article path to the older paths it was renamed from.
            by_path: Manual tags by the path they were set on.

        Returns:
            Each article path that gets a tag, with its tags sorted.
        """
        reached = {
            path: {ManualTag(tag=t, path=path) for t in tags} for path, tags in by_path.items()
        }
        for path, olds in origins.items():
            for old in olds:
                found = reached.setdefault(path, set())
                found.update(ManualTag(tag=t, path=old) for t in by_path.get(old, ()))
        return {path: tuple(sorted(tags)) for path, tags in reached.items() if tags}
