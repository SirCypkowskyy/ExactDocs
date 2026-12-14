"""Reading articles: the articles list and one article with its content."""

import operator
from collections.abc import Sequence
from typing import Any, Self

from pydantic import (
    ConfigDict,
    Field,
    field_validator,
)

from exactdocs.catalog.constants import (
    ARTICLE_SORT_FIELDS,
)
from exactdocs.catalog.dtos._base import Dto, Limit, Offset
from exactdocs.catalog.dtos._tags import ManualTagInfo, TagFilter, TagOriginsInfo
from exactdocs.catalog.models import (
    ManifestEntry,
    StoredArticle,
)
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_NAME,
    MAX_PATH,
    NOTICE,
    clean_path_prefix,
)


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
    sort: str | None = Field(
        default=None,
        max_length=MAX_NAME,
        description=(
            f"Sort by one of {', '.join(ARTICLE_SORT_FIELDS)}; prefix `-` for descending. "
            "Default: `path`. An unknown field is a 422."
        ),
    )
    """The sort field; its schema description names ``ARTICLE_SORT_FIELDS``."""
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


class GetArticleQuery(Dto):
    """Read the article at `path` of a version; no `ref` means the default version."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null or blank: the default version."""
    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The article's path in the repository."""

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


class ArticleInfo(Dto):
    """Where an article comes from and its metadata: everything but the text."""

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
    path: str
    """Path of the article in the repository, e.g. `docs/guide/auth.md`."""
    title: str
    """The article's title; untrusted repository text."""
    tags: list[str]
    """Every tag: from front matter, path rules and by hand."""
    tag_origins: list[TagOriginsInfo]
    """Every tag of `tags`, in the same order, with where it comes from. A tag can have several
    origins, e.g. a path rule and a hand edit.
    """
    manual_tags: list[ManualTagInfo]
    """The tags among `tags` set by hand, each with the path it was set on: this one or one it was
    renamed from. A tag set on both is listed for each.
    """
    size: int
    """Bytes of the article's text."""
    front_matter: dict[str, Any]
    """The article's front matter, parsed; untrusted repository data."""
    source_url: str | None
    """Link to the file at the commit; null when the host is unknown."""

    @classmethod
    def from_stored(
        cls, library: str, ref: str, stored: StoredArticle, source_url: str | None
    ) -> Self:
        """Map a stored article of the given version.

        Args:
            library: The library ID.
            ref: The version's ref.
            stored: The article with its manifest entry.
            source_url: Link to the file at the commit; ``None`` when the host is unknown.

        Returns:
            The article's metadata, without its text.
        """
        entry = stored.entry
        return cls(
            library=library,
            ref=ref,
            commit_sha=stored.commit_sha,
            manifest_id=stored.manifest_id,
            path=entry.path,
            title=entry.title,
            tags=list(entry.all_tags),
            tag_origins=[
                TagOriginsInfo(tag=tag, origins=list(origins)) for tag, origins in entry.tag_origins
            ],
            manual_tags=[ManualTagInfo(tag=t.tag, path=t.path) for t in entry.manual_tags],
            size=entry.size,
            front_matter=entry.front_matter,
            source_url=source_url,
        )


class Article(ArticleInfo):
    """One article with its Markdown, verbatim as imported."""

    content: str
    """The article's Markdown, verbatim as imported."""
    notes: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """How the request was read where it differs from what was sent: a ref read as the one
    imported version it names but for a leading `v`. Absent when it was read as sent."""

    @classmethod
    def with_content(cls, info: ArticleInfo, content: str, *, notes: Sequence[str] = ()) -> Self:
        """Add the text to an article's metadata.

        Args:
            info: The metadata.
            content: The article's Markdown.
            notes: How the request was read, where it differs from what was sent.

        Returns:
            The whole article.
        """
        return cls(**dict(info), content=content, notes=list(notes))
