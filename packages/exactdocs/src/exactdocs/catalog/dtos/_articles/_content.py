"""One article: reading it, with its content and where its tags come from."""

import operator
from collections.abc import Sequence
from typing import Any, Self

from pydantic import (
    ConfigDict,
    Field,
    field_validator,
)

from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.models import (
    StoredArticle,
    TagOrigin,
)
from exactdocs_kernel import (
    MAX_PATH,
    NOTICE,
)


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


class ManualTagInfo(Dto):
    """A tag set by hand, and the article path it was set on."""

    tag: str
    """The tag in its normal form: case-folded, inner spaces as `-`."""
    path: str
    """Where the tag was set: this article's path, or an older one it was renamed from. Change or
    remove the tag on this path.
    """


class TagOriginsInfo(Dto):
    """One tag of an article, and every place it comes from."""

    tag: str
    """The tag, as in `tags`."""
    origins: list[TagOrigin]
    """Where it comes from, at least one: `front_matter`, `path_rule`, `imported` (front matter
    or a path rule, not recorded which: a version imported before origins were kept), `manual`
    (set by hand; `manual_tags` says on which path).
    """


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
