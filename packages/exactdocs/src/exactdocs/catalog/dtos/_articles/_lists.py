"""Lists of articles: the list query, its tag filter and page, and article titles."""

import operator
from typing import Annotated, Self

from pydantic import (
    ConfigDict,
    Field,
    StringConstraints,
    WithJsonSchema,
    field_validator,
)

from exactdocs.catalog.constants import (
    ARTICLE_SORT_FIELDS,
)
from exactdocs.catalog.dtos._base import Dto, Limit, Offset
from exactdocs.catalog.models import (
    ManifestEntry,
    TagMatch,
    TagSelection,
)
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_NAME,
    NOTICE,
    clean_path_prefix,
    sort_schema,
)

type ArticleSort = Annotated[
    str, StringConstraints(max_length=MAX_NAME), WithJsonSchema(sort_schema(ARTICLE_SORT_FIELDS))
]
"""A sort of a version's articles as a request names it, by a field of ``ARTICLE_SORT_FIELDS``.
The value stays the text that was sent, and the use case answers an unknown field with a 422."""


class TagFilter(Dto):
    """Keep articles tagged with any (default) or all of `tags`; no tags keeps every article.

    Values are normalized like tags (case, trimmed); a value that is no tag is refused.
    """

    tags: list[str] = Field(default_factory=list)
    """The tags, as typed; normalized when the filter is applied."""
    match: TagMatch = TagMatch.ANY
    """`any`: at least one of `tags`; `all`: every one."""

    def selection(self) -> TagSelection:
        """Return the domain filter; ``TagSelection.of`` refuses a value that is no tag.

        Returns:
            The normalized selection.
        """
        return TagSelection.of(self.tags, self.match)


class ListArticlesQuery(Dto):
    """One page of a version's articles; no `ref` means the default version."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null or blank: the default version."""
    path_prefix: str = Field(default="", max_length=MAX_NAME)
    """Only paths inside this directory: `guide` matches `guide/install.md`, not `guide-old/x.md`.
    Matched literally against stored paths; empty lists everything.
    """
    tag_filter: TagFilter = Field(default_factory=TagFilter)
    """Applied before paging."""
    q: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description="Only articles whose path or title contains this text (any case).",
    )
    """Text filter on the path and title, applied before paging."""
    sort: ArticleSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. Default: `path`. An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists each field of ``ARTICLE_SORT_FIELDS``."""
    limit: Limit = DEFAULT_LIMIT
    """How many articles per page."""
    cursor: str | None = Field(default=None)
    """Opaque: only ever a `next_cursor`. It only works with the `sort` and filters of the
    request that returned it."""
    offset: Offset | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""

    @field_validator("ref", mode="before")
    @classmethod
    def _blank_ref_is_none(cls, value: object) -> object:
        """Treat a blank ref as none: the default version.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("path_prefix")
    @classmethod
    def _clean_path_prefix(cls, value: str) -> str:
        """Drop `.` and empty segments (`./guide//x`); refuse `..` and backslashes.

        Args:
            value: The prefix as sent.

        Returns:
            The prefix, its segments joined by `/`; a `..` segment or a backslash is refused.
        """
        return clean_path_prefix(value)


class ArticleSummary(Dto):
    """An article as listed in a tree: no content."""

    path: str
    """Path of the article in the repository, e.g. `docs/guide/auth.md`."""
    title: str
    """The article's title; untrusted repository text."""
    tags: list[str]
    """Every tag: from front matter, path rules and by hand."""
    size: int
    """Bytes of the article's text."""

    @classmethod
    def from_model(cls, entry: ManifestEntry) -> Self:
        """Map a manifest entry.

        Args:
            entry: The article's entry.

        Returns:
            The article without its text, with every tag.
        """
        return cls(path=entry.path, title=entry.title, tags=list(entry.all_tags), size=entry.size)


class ArticleList(Dto):
    """A page of articles of one manifest, sorted by path."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the fields below."""

    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The exact ref that answered (the default version when none was asked)."""
    commit_sha: str
    """The commit the version was imported at."""
    manifest_id: str
    """ID of the manifest that serves the version."""
    articles: list[ArticleSummary]
    """The articles of this page, in the requested order (by path by default)."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many articles match the filters (`path_prefix`, `tags`, `q`), across every page."""
    notes: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """How the request was read where it differs from what was sent: a ref read as the one
    imported version it names but for a leading `v`. Absent when it was read as sent."""


class GetArticleTitlesQuery(Dto):
    """Ask for the titles of some articles of one manifest, by path."""

    manifest_id: str = Field(min_length=1)
    """The manifest (any state)."""
    paths: list[str]
    """The article paths."""


class ArticleTitles(Dto):
    """Titles by article path; paths the manifest does not have are left out."""

    titles: dict[str, str]
    """The title of each path found."""
